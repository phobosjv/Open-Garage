"""Los coches del taller de quien los pide. El taller sale siempre de la sesion (WKS-R002)."""

from __future__ import annotations

from typing import NamedTuple, Unpack

from app.contexts.vehicles.domain.vehicle_model import ChosenModelNotFoundError, VehicleModel
from app.contexts.vehicles.domain.vehicle_unit import (
    NewUnit,
    UnitChanges,
    UnitNotFoundError,
    VehicleUnit,
    VinTakenError,
)
from app.contexts.vehicles.ports.photos import VehiclePhotos
from app.contexts.vehicles.ports.repositories import (
    UnitFilters,
    VehiclesStore,
    VehiclesTransaction,
)
from app.shared.audit import AuditEntry
from app.shared.clock import Clock
from app.shared.pagination import Page, PagedResult
from app.shared.principal import Principal, Role
from app.shared.search import search_words


class UnitWithModel(NamedTuple):
    unit: VehicleUnit
    model: VehicleModel


class Units:
    def __init__(
        self,
        write: VehiclesTransaction,
        read: VehiclesTransaction,
        photos: VehiclePhotos,
        clock: Clock,
    ) -> None:
        self._write = write
        self._read = read
        self._photos = photos
        self._clock = clock

    def list_page(
        self, actor: Principal, filters: UnitFilters, page: Page
    ) -> PagedResult[UnitWithModel]:
        with self._read() as store:
            found = store.units.list_page(actor.workshop_id, filters, page)
            items = [with_model(store, unit) for unit in found.items]
        return PagedResult(items, found.total)

    def search(self, actor: Principal, text: str, page: Page) -> PagedResult[UnitWithModel]:
        words = search_words(text)
        with self._read() as store:
            found = store.units.search(actor.workshop_id, words, page)
            items = [with_model(store, unit) for unit in found.items]
        return PagedResult(items, found.total)

    def get(self, actor: Principal, unit_id: str) -> UnitWithModel:
        with self._read() as store:
            return with_model(store, existing_unit(store, actor, unit_id))

    def create(self, actor: Principal, **data: Unpack[NewUnit]) -> UnitWithModel:
        unit = VehicleUnit.create(actor.workshop_id, self._clock(), **data)
        with self._write() as store:
            created = with_model(store, unit)
            _ensure_vin_is_free(store, unit)
            store.units.add(unit)
        return created

    def change(self, actor: Principal, unit_id: str, changes: UnitChanges) -> UnitWithModel:
        """Tambien archiva y recupera (VEH-R008)."""
        with self._write() as store:
            before = existing_unit(store, actor, unit_id)
            unit = before.changed(changes, self._clock())
            changed = with_model(store, unit)
            _ensure_vin_is_free(store, unit)
            store.units.update(unit)
        return changed

    def delete(self, actor: Principal, unit_id: str) -> None:
        """Para siempre, y solo si ya estaba archivado (VEH-R008).

        La foto se borra al final, ya confirmado lo demas: si algo falla, sigue ahi.
        """
        actor.require_role(Role.OWNER, Role.ADMIN)
        workshop_id = actor.workshop_id
        with self._write() as store:
            unit = existing_unit(store, actor, unit_id)
            unit.ensure_deletable()
            store.documents.release_unit(workshop_id, unit_id)
            store.units.delete(workshop_id, unit_id)
            store.audit.record(
                AuditEntry(
                    "vehicle_unit.deleted", unit_id, actor.account_id, workshop_id, self._clock()
                )
            )
        if unit.photo_path is not None:
            self._photos.delete(unit.photo_path)


def existing_unit(store: VehiclesStore, actor: Principal, unit_id: str) -> VehicleUnit:
    unit = store.units.get(actor.workshop_id, unit_id)
    if unit is None:
        raise UnitNotFoundError
    return unit


def with_model(store: VehiclesStore, unit: VehicleUnit) -> UnitWithModel:
    model = store.models.get(unit.model_id)
    if model is None:
        raise ChosenModelNotFoundError
    return UnitWithModel(unit, model)


def _ensure_vin_is_free(store: VehiclesStore, unit: VehicleUnit) -> None:
    """Solo en el propio taller: de otro no se avisa (WKS-R004)."""
    if unit.vin is None:
        return
    same = store.units.find_by_vin(unit.workshop_id, unit.vin)
    if same is not None and same.id != unit.id:
        raise VinTakenError(same)
