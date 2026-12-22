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
from app.contexts.vehicles.ports.repositories import (
    UnitFilters,
    VehiclesStore,
    VehiclesTransaction,
)
from app.shared.clock import Clock
from app.shared.pagination import Page, PagedResult
from app.shared.principal import Principal


class UnitWithModel(NamedTuple):
    unit: VehicleUnit
    model: VehicleModel


class Units:
    def __init__(self, write: VehiclesTransaction, read: VehiclesTransaction, clock: Clock) -> None:
        self._write = write
        self._read = read
        self._clock = clock

    def list_page(
        self, actor: Principal, filters: UnitFilters, page: Page
    ) -> PagedResult[UnitWithModel]:
        with self._read() as store:
            found = store.units.list_page(actor.workshop_id, filters, page)
            items = [_with_model(store, unit) for unit in found.items]
        return PagedResult(items, found.total)

    def get(self, actor: Principal, unit_id: str) -> UnitWithModel:
        with self._read() as store:
            return _with_model(store, _existing(store, actor, unit_id))

    def create(self, actor: Principal, **data: Unpack[NewUnit]) -> UnitWithModel:
        unit = VehicleUnit.create(actor.workshop_id, self._clock(), **data)
        with self._write() as store:
            created = _with_model(store, unit)
            _ensure_vin_is_free(store, unit)
            store.units.add(unit)
        return created

    def change(self, actor: Principal, unit_id: str, changes: UnitChanges) -> UnitWithModel:
        """Tambien archiva y recupera (VEH-R008)."""
        with self._write() as store:
            before = _existing(store, actor, unit_id)
            unit = before.changed(changes, self._clock())
            changed = _with_model(store, unit)
            _ensure_vin_is_free(store, unit)
            store.units.update(unit)
        return changed


def _existing(store: VehiclesStore, actor: Principal, unit_id: str) -> VehicleUnit:
    unit = store.units.get(actor.workshop_id, unit_id)
    if unit is None:
        raise UnitNotFoundError
    return unit


def _with_model(store: VehiclesStore, unit: VehicleUnit) -> UnitWithModel:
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
