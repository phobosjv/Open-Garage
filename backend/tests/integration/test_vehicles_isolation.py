"""Aislamiento de los coches entre dos talleres (TEST-R010, ADR-0012)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import NamedTuple

import pytest
import sqlalchemy as sa
from vehicles_support import NOW, VIN, a_model, a_unit

from app.container import Container
from app.contexts.identity.domain.workshop import Workshop
from app.contexts.vehicles.domain.vehicle_model import VehicleModel
from app.contexts.vehicles.domain.vehicle_unit import VehicleUnit
from app.contexts.vehicles.ports.repositories import UnitFilters, VehiclesTransaction
from app.shared.errors import NotFoundError
from app.shared.pagination import Page

pytestmark = pytest.mark.usefixtures("no_initial_models")

Saved = Callable[[], dict[str, list[sa.Row]]]


class Neighbours(NamedTuple):
    """Dos talleres con un coche activo y otro archivado, los cuatro del mismo modelo."""

    model: VehicleModel
    north: list[VehicleUnit]
    south: list[VehicleUnit]


@pytest.fixture
def vehicles(container: Container) -> VehiclesTransaction:
    return container.vehicles_transaction


@pytest.fixture
def neighbours(container: Container, vehicles: VehiclesTransaction) -> Neighbours:
    workshops = [Workshop.create(name, NOW) for name in ("Taller Norte", "Taller Sur")]
    with container.identity_transaction() as identity:
        for workshop in workshops:
            identity.workshops.add(workshop)
    model = a_model()
    north, south = (
        [
            a_unit(workshop.id, model, vin=VIN, alias="Activo"),
            a_unit(workshop.id, model, alias="Archivado", is_archived=True),
        ]
        for workshop in workshops
    )
    with vehicles() as store:
        store.models.add(model)
        for unit in north + south:
            store.units.add(unit)
    return Neighbours(model, north, south)


def test_each_workshop_only_reads_its_own(
    vehicles: VehiclesTransaction, neighbours: Neighbours
) -> None:
    """AC-107 y AC-202: el mismo VIN en los dos, y cada uno encuentra el suyo."""
    model, north, south = neighbours

    with vehicles() as store:
        for own, foreign in ((north, south), (south, north)):
            workshop_id = own[0].workshop_id
            assert [store.units.get(workshop_id, unit.id) for unit in own] == own
            assert [store.units.get(workshop_id, unit.id) for unit in foreign] == [None, None]
            assert store.units.find_by_vin(workshop_id, VIN) == own[0]
            for unit in own:
                for model_id in (None, model.id):
                    filters = UnitFilters(is_archived=unit.is_archived, model_id=model_id)
                    listed = store.units.list_page(workshop_id, filters, Page())
                    assert (list(listed.items), listed.total) == ([unit], 1)


def test_vin_of_another_workshop_is_not_found(
    vehicles: VehiclesTransaction, neighbours: Neighbours
) -> None:
    north = neighbours.north[0]

    with vehicles() as store:
        store.units.update(replace(north, vin=None))

        assert store.units.find_by_vin(north.workshop_id, VIN) is None


def test_car_of_another_workshop_cannot_be_changed(
    vehicles: VehiclesTransaction, neighbours: Neighbours, saved: Saved
) -> None:
    """AC-202: tampoco vale para llevarselo al taller propio."""
    before = saved()
    stolen = replace(neighbours.south[0], workshop_id=neighbours.north[0].workshop_id, vin=None)

    with pytest.raises(NotFoundError, match="No se encontró el coche"), vehicles() as store:
        store.units.update(stolen)

    assert saved() == before


def test_unknown_car_gets_the_same_answer(
    vehicles: VehiclesTransaction, neighbours: Neighbours
) -> None:
    """AC-202: no se distingue de uno que es de otro taller."""
    unknown = a_unit(neighbours.north[0].workshop_id, neighbours.model)

    with pytest.raises(NotFoundError, match="No se encontró el coche"), vehicles() as store:
        store.units.update(unknown)


def test_replacing_a_model_reaches_every_workshop_and_only_that_model(
    vehicles: VehiclesTransaction, neighbours: Neighbours
) -> None:
    """AC-010. Es la unica operacion que cruza talleres, y no devuelve nada."""
    model, north, south = neighbours
    replacement, other = a_model(power_cv=110), a_model(name="León")
    unrelated = a_unit(north[0].workshop_id, other)

    with vehicles() as store:
        store.models.add(replacement)
        store.models.add(other)
        store.units.add(unrelated)
        store.replacement.replace_model(model.id, replacement.id)
        store.models.delete(model.id)

        for unit in north + south:
            moved = replace(unit, model_id=replacement.id)
            assert store.units.get(unit.workshop_id, unit.id) == moved
        assert store.units.get(unrelated.workshop_id, unrelated.id) == unrelated
