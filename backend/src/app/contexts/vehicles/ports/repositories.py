"""Lo que `vehicles` necesita guardar y como lo pide (ARCH-R003)."""

from __future__ import annotations

from collections.abc import Callable, Collection
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Protocol

from app.contexts.vehicles.domain.vehicle_model import VehicleKind, VehicleModel
from app.contexts.vehicles.domain.vehicle_unit import VehicleUnit
from app.shared.audit import AuditLog
from app.shared.pagination import Page, PagedResult
from app.shared.search import SearchWord


@dataclass(frozen=True, kw_only=True)
class ModelFilters:
    """Se combinan entre si. En `text`, cada palabra debe aparecer en alguno de sus nombres."""

    brand: str | None = None
    kind: VehicleKind | None = None
    text: str = ""


@dataclass(frozen=True, kw_only=True)
class UnitFilters:
    is_archived: bool = False
    model_id: str | None = None
    customer_id: str | None = None


class VehicleModelRepository(Protocol):
    """`add` y `update` lanzan ModelAlreadyExistsError si ya hay uno igual."""

    def list_page(self, filters: ModelFilters, page: Page) -> PagedResult[VehicleModel]:
        """Por marca, nombre y primer ano."""

    def list_brands(self, page: Page) -> PagedResult[str]: ...
    def get(self, model_id: str) -> VehicleModel | None: ...
    def find_same(self, model: VehicleModel) -> VehicleModel | None:
        """El que ya ocupa su lugar, que puede ser el mismo (VEH-R006)."""

    def find_brand(self, brand: str) -> str | None:
        """Como esta escrita ya esa marca (VEH-R006)."""

    def add(self, model: VehicleModel) -> None: ...
    def update(self, model: VehicleModel) -> None: ...
    def rename_brand(self, brand: str) -> None:
        """La escribe asi en todos sus modelos."""

    def delete(self, model_id: str) -> None:
        """Lanza ConflictError si algun coche o documento lo usa todavia (VEH-R007)."""


class VehicleUnitRepository(Protocol):
    """`add` y `update` lanzan VinTakenError, o ValidationError si no existe el modelo o el cliente.

    `update` y `delete` lanzan NotFoundError si no existe o es de otro taller.
    """

    def list_page(
        self, workshop_id: str, filters: UnitFilters, page: Page
    ) -> PagedResult[VehicleUnit]:
        """Por alias."""

    def search(
        self, workshop_id: str, words: Collection[SearchWord], page: Page
    ) -> PagedResult[VehicleUnit]:
        """Tambien los archivados, detras de los demas (SEA-R009)."""

    def get(self, workshop_id: str, unit_id: str) -> VehicleUnit | None: ...
    def find_by_vin(self, workshop_id: str, vin: str) -> VehicleUnit | None: ...
    def add(self, unit: VehicleUnit) -> None: ...
    def update(self, unit: VehicleUnit) -> None: ...
    def delete(self, workshop_id: str, unit_id: str) -> None:
        """Antes hay que soltar sus documentos: la base de datos no deja que se queden sin el."""


class ModelReplacement(Protocol):
    """Lo unico que alcanza a los coches de todos los talleres, sin mostrar ninguno."""

    def replace_model(self, model_id: str, replacement_id: str) -> None: ...


class VehicleDocuments(Protocol):
    """Los documentos de modelos y coches. Son de `documents`: aqui no se ven (ARCH-R002)."""

    def replace_model(self, model_id: str, replacement_id: str) -> None:
        """Los de todos los talleres, tambien los de las papeleras (VEH-R007)."""

    def release_unit(self, workshop_id: str, unit_id: str) -> None:
        """Los deja sin ese coche. A la papelera van los privados que solo eran suyos (DOC-R013)."""


class VehiclesStore(Protocol):
    """Los repositorios y el registro dentro de una misma transaccion (DATA-R009)."""

    models: VehicleModelRepository
    units: VehicleUnitRepository
    replacement: ModelReplacement
    documents: VehicleDocuments
    audit: AuditLog


VehiclesTransaction = Callable[[], AbstractContextManager[VehiclesStore]]
