"""Los indices de busqueda. Los crea y los mantiene la migracion 0011 (ADR-0020).

Aqui solo se consultan. Lo que alguien escribe llega entre comillas y sin signos: nunca se toma
por una orden del buscador.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

import sqlalchemy as sa
from sqlalchemy.orm import Session as DbSession

from app.contexts.documents.adapters.tables import AnnotationRow, DocumentRow
from app.contexts.documents.domain.search import MatchSource
from app.shared.search import SearchWord, WordForm

_TEXTS = sa.table("document_text_index", sa.column("rowid"), sa.column("rank"))
_DETAILS = sa.table(
    "document_details_index",
    sa.column("title"),
    sa.column("description"),
    sa.column("original_name"),
    sa.column("document_id"),
)
_ANNOTATIONS = sa.table(
    "annotation_index", sa.column("text"), sa.column("annotation_id"), sa.column("rank")
)

# Para el indice son letras, y al escribirlas en un teclado se suelen cambiar por estas otras.
_PRINTED_SIGNS = (
    (re.compile(r"\d+a"), "ª"),
    (re.compile(r"(?:\d+|n)o"), "º"),
    (re.compile(r"[a-z]+2"), "²"),
    (re.compile(r"[a-z]+3"), "³"),
)


def every(words: Iterable[SearchWord]) -> str:
    return " AND ".join(f"({_any_form(word)})" for word in words)


def some(words: Iterable[SearchWord]) -> str:
    return " OR ".join(_any_form(word) for word in words)


def _any_form(word: SearchWord) -> str:
    return " OR ".join(option for form in word.forms for option in _options(form))


def _options(form: WordForm) -> Iterable[str]:
    yield f'"{form.text}" *' if form.is_beginning else f'"{form.text}"'
    before, last = form.text[: form.text.rfind(" ") + 1], form.text.split()[-1]
    for shape, sign in _PRINTED_SIGNS:
        if shape.fullmatch(last):
            yield f'"{before}{last[:-1]}{sign}"'


def _matches(index: sa.TableClause, expression: str) -> sa.ColumnElement[bool]:
    return sa.literal_column(index.name).op("MATCH")(expression)


def documents_with(expression: str, *columns: str) -> sa.Select[str]:
    """Los que la cumplen en alguno de esos datos."""
    within = f"{{{' '.join(columns)}}} : ({expression})"
    return sa.select(_DETAILS.c.document_id).where(_matches(_DETAILS, within))


def places_with(source: MatchSource, expression: str) -> sa.Select[int | str, float]:
    """Las paginas o las anotaciones. El `rank` de FTS5 es menor cuanto mas trata de ello."""
    index, place = _TEXTS, _TEXTS.c.rowid
    if source is MatchSource.ANNOTATION:
        index, place = _ANNOTATIONS, _ANNOTATIONS.c.annotation_id
    found = sa.select(place.label("id"), index.c.rank.label("rank"))
    return found.where(_matches(index, expression))


def rebuild(db: DbSession) -> None:
    """Primero se arregla: de uno estropeado no se puede ni borrar."""
    for index in (_TEXTS, _DETAILS, _ANNOTATIONS):
        db.execute(sa.text(f"INSERT INTO {index.name}({index.name}) VALUES ('rebuild')"))  # noqa: S608
    document, note = DocumentRow, AnnotationRow
    details = (document.title, document.description, document.original_name, document.id)
    _refill(db, _DETAILS, sa.select(*details))
    _refill(db, _ANNOTATIONS, sa.select(note.text, note.id))


def _refill(db: DbSession, index: sa.TableClause, rows: sa.Select[*tuple[object, ...]]) -> None:
    """Estos dos guardan su propia copia, y tambien puede faltarle algo."""
    columns = [column.name for column in index.c if column.name != "rank"]
    db.execute(sa.delete(index))
    db.execute(sa.insert(index).from_select(columns, rows))
