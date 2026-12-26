"""Lo que hace falta para buscar documentos (ARCH-R003, ADR-0020)."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from app.contexts.documents.domain.document import DocumentKind
from app.contexts.documents.domain.search import FoundDocument, Match
from app.shared.pagination import Page, PagedResult
from app.shared.search import SearchWord


@dataclass(frozen=True, kw_only=True)
class DocumentFilters:
    category_ids: Collection[str] | None = None  # None: cualquiera
    kind: DocumentKind | None = None
    model_id: str | None = None
    # Vinculado a alguno de estos.
    model_ids: Collection[str] | None = None
    vehicle_id: str | None = None
    only_own: bool = False
    only_shared: bool = False
    is_trashed: bool = False


@dataclass(frozen=True, kw_only=True)
class KnownWord:
    """Una palabra, y lo que nombra fuera de los textos del documento."""

    word: SearchWord
    kinds: Collection[DocumentKind]
    category_ids: Collection[str]
    model_ids: Collection[str]
    # Solo coches del taller que busca.
    vehicle_ids: Collection[str]
    # Las marcas, en la forma de compararlas (VEH-R006).
    brand_keys: Collection[str] = ()


@dataclass(frozen=True, kw_only=True)
class ChosenVehicle:
    """El coche para el que se busca o, sin el, solo su modelo (SEA-R008)."""

    vehicle_id: str | None
    model_id: str
    # La de su modelo, en la forma de compararla (VEH-R006).
    brand_key: str
    other_engine_ids: Collection[str]


@dataclass(frozen=True, kw_only=True)
class DocumentQuery:
    words: Sequence[KnownWord] = ()
    in_text: bool = False
    chosen: ChosenVehicle | None = None
    filters: DocumentFilters = field(default_factory=DocumentFilters)


class DocumentSearch(Protocol):
    def find(
        self, workshop_id: str, query: DocumentQuery, page: Page
    ) -> PagedResult[FoundDocument]:
        """Con el mismo filtro que la lista: lo suyo y lo compartido (WKS-R006)."""

    def find_inside(
        self, workshop_id: str, document_id: str, words: Sequence[KnownWord], page: Page
    ) -> PagedResult[Match]:
        """En uno solo, todos los sitios y por orden de pagina. Nada si no lo encontraria `find`."""

    def rebuild_index(self) -> None:
        """Desde lo guardado, aunque el indice este estropeado (DATA-R010)."""


class CategoryNames(Protocol):
    """Los nombres de las categorias. Son de `taxonomy`: aqui solo se busca por ellos."""

    def named(self, word: SearchWord) -> Collection[str]:
        """Las que la llevan en su nombre, y todas las que cuelgan de ellas."""


class VehicleNames(Protocol):
    """Los modelos y los coches. Son de `vehicles`: aqui solo se busca por ellos."""

    def models_named(self, word: SearchWord) -> Collection[str]: ...

    def units_named(self, workshop_id: str, word: SearchWord) -> Collection[str]:
        """Por su alias o por su modelo."""

    def models_made_in(self, year: int) -> Collection[str]: ...

    def model_of(self, workshop_id: str, unit_id: str) -> str | None:
        """None si el coche no existe o es de otro taller (WKS-R004)."""

    def other_engines(self, model_id: str) -> Collection[str] | None:
        """El mismo modelo con otro motor, y algun ano en comun. None si no existe."""

    def brand_of(self, model_id: str) -> str | None:
        """Su marca, en la forma de compararla. None si no existe."""

    def brands_named(self, word: SearchWord) -> Collection[str]:
        """Las marcas en las que esta, en la forma de compararlas."""
