"""Ayudas para probar `vehicles`. Talleres, matriculas y VIN son inventados (TEST-R006)."""

from __future__ import annotations

from datetime import UTC, datetime

from app.contexts.vehicles.domain.vehicle_model import Fuel, ModelChanges, VehicleKind, VehicleModel
from app.contexts.vehicles.domain.vehicle_unit import UnitChanges, VehicleUnit
from app.contexts.vehicles.ports.repositories import (
    ModelFilters,
    UnitFilters,
    VehiclesTransaction,
)
from app.shared.ids import new_id
from app.shared.pagination import Page

NOW = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
VIN = "ZZZTEST0000000001"
ALL = ModelFilters()
ACTIVE = UnitFilters()

_IBIZA = VehicleModel.create(
    NOW,
    kind=VehicleKind.CAR,
    brand="SEAT",
    name="Ibiza",
    year_from=1999,
    year_to=2002,
    fuel=Fuel.DIESEL,
    displacement_cc=1896,
    power_cv=90,
)


def a_model(**changes: object) -> VehicleModel:
    """El Ibiza de la spec, con lo que se quiera cambiar."""
    changed: ModelChanges = {**changes}  # type: ignore[typeddict-item]
    values = _IBIZA.changed(changed, NOW)
    return VehicleModel(**{**vars(values), "id": new_id()})


def a_unit(workshop_id: str, model: VehicleModel, **changes: object) -> VehicleUnit:
    unit = VehicleUnit.create(workshop_id, NOW, alias="Ibiza rojo", model_id=model.id)
    changed: UnitChanges = {**changes}  # type: ignore[typeddict-item]
    return unit.changed(changed, NOW)


def add(vehicles: VehiclesTransaction, *items: VehicleModel | VehicleUnit) -> None:
    with vehicles() as store:
        for item in items:
            if isinstance(item, VehicleModel):
                store.models.add(item)
            else:
                store.units.add(item)


def list_models(vehicles: VehiclesTransaction, filters: ModelFilters = ALL) -> list[VehicleModel]:
    with vehicles() as store:
        return list(store.models.list_page(filters, Page()).items)


def list_units(
    vehicles: VehiclesTransaction, workshop_id: str, filters: UnitFilters = ACTIVE
) -> list[VehicleUnit]:
    with vehicles() as store:
        return list(store.units.list_page(workshop_id, filters, Page()).items)
