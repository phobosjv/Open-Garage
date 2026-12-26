"""Buscar documentos. Lo que se busca no se guarda en ninguna parte (SEA-R006).

El taller sale siempre de la sesion (WKS-R002).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from app.contexts.documents.application.documents import visible_document
from app.contexts.documents.domain.document import DocumentKind
from app.contexts.documents.domain.search import FoundDocument, Match, ensure_possible_year
from app.contexts.documents.ports.repositories import DocumentsStore, DocumentsTransaction
from app.contexts.documents.ports.search import (
    ChosenVehicle,
    DocumentFilters,
    DocumentQuery,
    KnownWord,
)
from app.shared.clock import Clock
from app.shared.errors import ValidationError
from app.shared.pagination import Page, PagedResult
from app.shared.principal import Principal
from app.shared.search import SearchWord, search_words

_ONLY_COUNT = Page(1)


@dataclass(frozen=True, kw_only=True)
class SearchTerms:
    """Lo que pide quien busca. Todo se puede omitir."""

    text: str | None = field(default=None, repr=False)
    in_text: bool = False
    vehicle_id: str | None = None
    model_id: str | None = None
    year: int | None = None
    category_id: str | None = None
    filters: DocumentFilters = field(default_factory=DocumentFilters)


@dataclass(frozen=True, kw_only=True)
class Findings:
    found: PagedResult[FoundDocument]
    # Cuantos habria buscando tambien dentro. Solo si asi no hay ninguno (SEA-R004).
    inside_total: int | None


class Searches:
    def __init__(
        self, write: DocumentsTransaction, read: DocumentsTransaction, clock: Clock
    ) -> None:
        self._write = write
        self._read = read
        self._clock = clock

    def find(self, actor: Principal, terms: SearchTerms, page: Page) -> Findings:
        words = () if terms.text is None else search_words(terms.text)
        if terms.vehicle_id is not None and terms.model_id is not None:
            raise ValidationError(
                "Elige un coche o un modelo, no los dos", {"fields": ["model_id"]}
            )
        if terms.year is not None:
            ensure_possible_year(terms.year, self._clock())
        with self._read() as store:
            query = _understand(store, actor.workshop_id, words, terms)
            found = _find(store, actor.workshop_id, query, page)
            if terms.in_text or not words or found.total:
                return Findings(found=found, inside_total=None)
            inside = query and replace(query, in_text=True)
            total = _find(store, actor.workshop_id, inside, _ONLY_COUNT).total
        return Findings(found=found, inside_total=total)

    def find_inside(
        self, actor: Principal, document_id: str, text: str, page: Page
    ) -> PagedResult[Match]:
        words = search_words(text)
        with self._read() as store:
            visible_document(store, actor, document_id)
            known = [_look_up(store, actor.workshop_id, word) for word in words]
            return store.search.find_inside(actor.workshop_id, document_id, known, page)

    def rebuild_index(self) -> None:
        """Mientras dura se puede consultar, pero no guardar nada."""
        with self._write() as store:
            store.search.rebuild_index()


def _find(
    store: DocumentsStore, workshop_id: str, query: DocumentQuery | None, page: Page
) -> PagedResult[FoundDocument]:
    return PagedResult([], 0) if query is None else store.search.find(workshop_id, query, page)


def _understand(
    store: DocumentsStore, workshop_id: str, words: tuple[SearchWord, ...], terms: SearchTerms
) -> DocumentQuery | None:
    """None si el coche o el modelo no existen: no sirve nada, tampoco lo general (WKS-R004)."""
    chosen = None
    if terms.vehicle_id is not None or terms.model_id is not None:
        chosen = _choose(store, workshop_id, terms.vehicle_id, terms.model_id)
        if chosen is None:
            return None
    filters = terms.filters
    if terms.category_id is not None:
        filters = replace(filters, category_ids=store.branch.ids(terms.category_id))
    if terms.year is not None:
        filters = replace(filters, model_ids=store.vehicle_names.models_made_in(terms.year))
    known = [_look_up(store, workshop_id, word) for word in words]
    return DocumentQuery(words=known, in_text=terms.in_text, chosen=chosen, filters=filters)


def _choose(
    store: DocumentsStore, workshop_id: str, vehicle_id: str | None, model_id: str | None
) -> ChosenVehicle | None:
    names = store.vehicle_names
    if vehicle_id is not None:
        model_id = names.model_of(workshop_id, vehicle_id)
    if model_id is None:
        return None
    brand_key, others = names.brand_of(model_id), names.other_engines(model_id)
    if brand_key is None or others is None:
        return None
    return ChosenVehicle(
        vehicle_id=vehicle_id, model_id=model_id, brand_key=brand_key, other_engine_ids=others
    )


def _look_up(store: DocumentsStore, workshop_id: str, word: SearchWord) -> KnownWord:
    vehicles = store.vehicle_names
    return KnownWord(
        word=word,
        kinds=[kind for kind in DocumentKind if word.is_in(kind.label)],
        category_ids=store.category_names.named(word),
        model_ids=vehicles.models_named(word),
        vehicle_ids=vehicles.units_named(workshop_id, word),
        brand_keys=vehicles.brands_named(word),
    )
