"""La busqueda de documentos sobre SQLite y FTS5 (ADR-0020).

Primero se mira que palabras estan en los datos de cada documento que ve el taller. Las que falten
tienen que estar juntas en una de sus paginas o en una anotacion (SEA-R002 y SEA-R003). En que
paginas estan solo se mira en los que se van a mostrar: una palabra corriente sale en miles.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, NamedTuple

import sqlalchemy as sa
from sqlalchemy.orm import InstrumentedAttribute
from sqlalchemy.orm import Session as DbSession

from app.contexts.documents.adapters import search_index as index
from app.contexts.documents.adapters.tables import (
    AnnotationRow,
    DocumentChunkRow,
    DocumentRow,
)
from app.contexts.documents.adapters.visibility import (
    conditions,
    is_linked_to_brand,
    is_linked_to_model,
    is_linked_to_vehicle,
)
from app.contexts.documents.domain.search import (
    MAX_MATCHES,
    Fit,
    FoundDocument,
    Match,
    MatchSource,
    excerpt,
)
from app.contexts.documents.ports.repositories import DocumentRepository
from app.contexts.documents.ports.search import ChosenVehicle, DocumentQuery, KnownWord
from app.shared.pagination import Page, PagedResult

# Una pagina enorme no puede alargar la busqueda: de cada una solo se ensena un trozo.
_READ_CHARACTERS = 100_000
_FITS = tuple(Fit)
# Las anotaciones van delante: alguien las escribio a proposito.
_BEST_SOURCES = (MatchSource.ANNOTATION, MatchSource.PAGE)
type _Row = type[AnnotationRow] | type[DocumentChunkRow]
type _Number = InstrumentedAttribute[int] | InstrumentedAttribute[int | None]
# De donde sale cada sitio, y donde pone su pagina.
_ROWS: Mapping[MatchSource, tuple[_Row, _Number]] = {
    MatchSource.ANNOTATION: (AnnotationRow, AnnotationRow.page),
    MatchSource.PAGE: (DocumentChunkRow, DocumentChunkRow.position),
}


class _Place(NamedTuple):
    """Una pagina o una anotacion."""

    source: MatchSource
    id: object  # un numero o un texto, segun lo que sea


@dataclass
class _Inside:
    """En cuantos sitios de un documento estan las palabras, y los mejores."""

    count: int = 0
    best: list[_Place] = field(default_factory=list)


class _Candidate(NamedTuple):
    document_id: str
    fit: int | None
    # Las palabras que no estan en sus datos: un bit por cada una.
    missing: int
    # Donde estan esas, y cuanto trata de lo que se busca. Menor cuanto mejor.
    relevance: tuple[int, float] = (0, 0)

    @property
    def order(self) -> tuple[int, bool, tuple[int, float]]:
        """Los que empatan se quedan en el orden en que llegan de la base de datos."""
        return self.fit or 0, bool(self.missing), self.relevance


class SqlDocumentSearch:
    """Toda consulta lleva el filtro de lo que ve el taller (WKS-R006)."""

    def __init__(self, db: DbSession, documents: DocumentRepository) -> None:
        self._db = db
        self._documents = documents

    def find(
        self, workshop_id: str, query: DocumentQuery, page: Page
    ) -> PagedResult[FoundDocument]:
        found = self._candidates(workshop_id, query)
        looks_inside = query.in_text and bool(query.words)
        if looks_inside:
            found = self._with_the_rest_inside(workshop_id, query, found)
        else:
            found = [each for each in found if not each.missing]
        shown = sorted(found, key=lambda each: each.order)[page.offset :][: page.limit]
        inside = self._look_inside(workshop_id, query, shown) if looks_inside else {}
        return PagedResult(self._describe(workshop_id, query, shown, inside), len(found))

    def find_inside(
        self, workshop_id: str, document_id: str, words: Sequence[KnownWord], page: Page
    ) -> PagedResult[Match]:
        query = DocumentQuery(words=words, in_text=True)
        is_this = DocumentRow.id == document_id
        this = self._candidates(workshop_id, query, is_this)
        if not this:
            return PagedResult([], 0)
        document = self._documents.get_many(workshop_id, [document_id])[document_id]
        has_pages = document.file.format.has_pages
        places = self._every_place(workshop_id, query, this, has_pages)
        shown = places[page.offset :][: page.limit]
        texts = self._read(shown)
        matches = [_to_match(place, texts[place], words, has_pages) for place in shown]
        return PagedResult(matches, len(places))

    def rebuild_index(self) -> None:
        index.rebuild(self._db)

    def _candidates(
        self, workshop_id: str, query: DocumentQuery, *also: sa.ColumnElement[bool]
    ) -> Sequence[_Candidate]:
        """Los que ve el taller y cumplen los filtros, con las palabras que les faltan."""
        fit = sa.null() if query.chosen is None else _fit(workshop_id, query.chosen)
        known = [_is_known_by(workshop_id, word) for word in query.words]
        rows = sa.select(DocumentRow.id, fit, *known)
        rows = rows.where(*conditions(workshop_id, query.filters), *also)
        if query.chosen is not None:
            rows = rows.where(fit.is_not(None))
        if query.words:
            all_of_them = index.every(each.word for each in query.words)
            in_title = index.documents_with(all_of_them, "title")
            rows = rows.order_by(DocumentRow.id.in_(in_title).desc())
        rows = rows.order_by(*_newest_first(query))
        return [
            _Candidate(document_id, fits, _missing_from(are_known))
            for document_id, fits, *are_known in self._db.execute(rows)
        ]

    def _with_the_rest_inside(
        self, workshop_id: str, query: DocumentQuery, candidates: Sequence[_Candidate]
    ) -> Sequence[_Candidate]:
        """Quita los que no tienen dentro las palabras que les faltan."""
        incomplete = [each for each in candidates if each.missing]
        relevance: dict[str, tuple[int, float]] = {}
        for order, source in enumerate(_BEST_SOURCES):
            hit = _hits(source, workshop_id, query, incomplete)
            best = sa.select(hit.c.document_id, sa.func.min(hit.c.rank))
            for document_id, rank in self._db.execute(best.group_by(hit.c.document_id)):
                relevance.setdefault(document_id, (order, rank))
        return [
            each._replace(relevance=relevance[each.document_id]) if each.missing else each
            for each in candidates
            if not each.missing or each.document_id in relevance
        ]

    def _look_inside(
        self, workshop_id: str, query: DocumentQuery, shown: Sequence[_Candidate]
    ) -> Mapping[str, _Inside]:
        inside: defaultdict[str, _Inside] = defaultdict(_Inside)
        for source in _BEST_SOURCES:
            hit = _numbered(_hits(source, workshop_id, query, shown))
            best = sa.select(hit).where(hit.c.place <= MAX_MATCHES).order_by(hit.c.place)
            for document_id, item_id, place, total in self._db.execute(best):
                found = inside[document_id]
                found.count += total if place == 1 else 0
                if len(found.best) < MAX_MATCHES:
                    found.best.append(_Place(source, item_id))
        return inside

    def _every_place(
        self,
        workshop_id: str,
        query: DocumentQuery,
        this: Sequence[_Candidate],
        has_pages: bool,
    ) -> Sequence[_Place]:
        """Por paginas, y delante lo que no tiene. En la misma, primero lo que alguien escribio."""
        found: list[tuple[int, _Place]] = []
        for source, order in (
            (MatchSource.ANNOTATION, (AnnotationRow.created_at, AnnotationRow.id)),
            (MatchSource.PAGE, (DocumentChunkRow.position,)),
        ):
            row, number = _ROWS[source]
            hit = _hits(source, workshop_id, query, this)
            rows = sa.select(number, row.id).join_from(hit, row, row.id == hit.c.id)
            is_numbered = has_pages or source is MatchSource.ANNOTATION
            for at, item_id in self._db.execute(rows.order_by(*order)):
                found.append((at if at and is_numbered else 0, _Place(source, item_id)))
        return [place for _, place in sorted(found, key=lambda each: each[0])]

    def _describe(
        self,
        workshop_id: str,
        query: DocumentQuery,
        shown: Sequence[_Candidate],
        inside: Mapping[str, _Inside],
    ) -> Sequence[FoundDocument]:
        documents = self._documents.get_many(workshop_id, [each.document_id for each in shown])
        texts = self._read([place for each in inside.values() for place in each.best])
        described = []
        for candidate in shown:
            document = documents[candidate.document_id]
            found = inside.get(candidate.document_id, _Inside())
            has_pages = document.file.format.has_pages
            matches = [
                _to_match(place, texts[place], query.words, has_pages) for place in found.best
            ]
            fit = None if candidate.fit is None else _FITS[candidate.fit]
            described.append(
                FoundDocument(document=document, fit=fit, match_count=found.count, matches=matches)
            )
        return described

    def _read(self, places: Sequence[_Place]) -> Mapping[_Place, tuple[int | None, str]]:
        """La pagina y el texto. Los sitios ya vienen filtrados por lo que ve el taller."""
        found: dict[_Place, tuple[int | None, str]] = {}
        for source, (row, number) in _ROWS.items():
            ids = [place.id for place in places if place.source is source]
            text = sa.func.substr(row.text, 1, _READ_CHARACTERS)
            query = sa.select(row.id, number, text).where(row.id.in_(ids))
            found |= {
                _Place(source, each[0]): (each[1], each[2]) for each in self._db.execute(query)
            }
        return found


def _to_match(
    place: _Place, read: tuple[int | None, str], words: Sequence[KnownWord], has_pages: bool
) -> Match:
    number, text = read
    return Match(
        source=place.source,
        page=number if has_pages or place.source is MatchSource.ANNOTATION else None,
        fragments=excerpt(text, [each.word for each in words]),
    )


def _missing_from(are_known: Sequence[object]) -> int:
    return sum(1 << place for place, is_known in enumerate(are_known) if not is_known)


def _is_known_by(workshop_id: str, known: KnownWord) -> sa.ColumnElement[bool]:
    """Si la palabra esta en sus datos. De uno ajeno no cuenta como se llamaba el fichero."""
    document = DocumentRow
    wanted = index.every([known.word])
    in_file_name = document.id.in_(index.documents_with(wanted, "original_name"))
    return sa.or_(
        document.id.in_(index.documents_with(wanted, "title", "description")),
        sa.and_(document.workshop_id == workshop_id, in_file_name),
        document.kind.in_(known.kinds),
        document.category_id.in_(known.category_ids),
        is_linked_to_brand(known.brand_keys),
        is_linked_to_model(known.model_ids),
        is_linked_to_vehicle(workshop_id, known.vehicle_ids),
    )


# Any: cada criterio ordena una columna de otro tipo, y ninguno se lee.
def _newest_first(query: DocumentQuery) -> tuple[sa.UnaryExpression[Any], ...]:
    """Lo de un coche, sin palabras, va por la fecha del documento, si la tiene (SEA-R011).

    Se comparan como texto: una fecha queda detras de lo subido ese mismo dia.
    """
    uploaded = DocumentRow.created_at
    if query.words or query.chosen is None or query.chosen.vehicle_id is None:
        return uploaded.desc(), DocumentRow.id.asc()
    dated = sa.func.coalesce(DocumentRow.issued_on, uploaded)
    return dated.desc(), uploaded.desc(), DocumentRow.id.asc()


def _fit(workshop_id: str, chosen: ChosenVehicle) -> sa.ColumnElement[int | None]:
    """El lugar que ocupa en `Fit`, o nulo si no sirve para ese coche (SEA-R008).

    General es lo que se marco asi y lo de su marca. Lo que no tiene nada no sirve: asi, uno
    compartido con solo coches de otro taller no revela que los tiene (WKS-R004).
    """
    vehicle_ids = [] if chosen.vehicle_id is None else [chosen.vehicle_id]
    reasons = {
        Fit.VEHICLE: is_linked_to_vehicle(workshop_id, vehicle_ids),
        Fit.MODEL: is_linked_to_model([chosen.model_id]),
        Fit.OTHER_ENGINE: is_linked_to_model(chosen.other_engine_ids),
        Fit.GENERAL: sa.or_(DocumentRow.is_general, is_linked_to_brand([chosen.brand_key])),
    }
    return sa.case(*((reason, _FITS.index(fit)) for fit, reason in reasons.items()))


def _hits(
    source: MatchSource, workshop_id: str, query: DocumentQuery, among: Sequence[_Candidate]
) -> sa.Subquery:
    """Las paginas de esos documentos, o las anotaciones del taller, con lo que les falta.

    Si no les falta nada, donde salga cualquiera de las palabras. Cada una se busca una sola vez,
    y los sitios se leen de un indice: si se fuera a la tabla por cada uno, una palabra corriente
    la leeria entera, con todos sus textos.
    """
    row: _Row
    if source is MatchSource.ANNOTATION:
        row, is_reachable = AnnotationRow, AnnotationRow.workshop_id == workshop_id
    else:
        row, is_reachable = DocumentChunkRow, sa.true()
    # En un solo valor: SQLite limita cuantos admite una consulta.
    missing = json.dumps({each.document_id: each.missing for each in among})
    these = sa.func.json_each(missing).table_valued("key", sa.column("value", sa.Integer))
    places = sa.select(row.id, row.document_id).where(is_reachable)
    places = places.join_from(these, row, row.document_id == these.c.key)
    words = [each.word for each in query.words]
    for place, word in enumerate(words):
        with_it = sa.select(index.places_with(source, index.every([word])).subquery().c.id)
        is_known = these.c.value.bitwise_and(1 << place) == 0
        places = places.where(sa.or_(is_known, row.id.in_(with_it)))
    found = places.cte("place").prefix_with("MATERIALIZED")
    hit = index.places_with(source, index.some(words)).subquery()
    columns = (found.c.document_id, found.c.id, hit.c.rank)
    return sa.select(*columns).join_from(hit, found, found.c.id == hit.c.id).subquery()


def _numbered(hit: sa.Subquery) -> sa.Subquery:
    """Dentro de cada documento, de la mejor a la peor, y cuantas son."""
    of_document = hit.c.document_id
    place = sa.func.row_number().over(partition_by=of_document, order_by=(hit.c.rank, hit.c.id))
    total = sa.func.count().over(partition_by=of_document)
    return sa.select(of_document, hit.c.id, place.label("place"), total.label("total")).subquery()
