"""Repositorios de `vehicles` con SQLite real (TEST-R004)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from vehicles_support import (
    ACTIVE,
    ALL,
    NOW,
    VIN,
    a_model,
    a_unit,
    add,
    list_models,
    list_units,
)

from app.container import Container
from app.contexts.identity.domain.workshop import Workshop
from app.contexts.vehicles.domain.vehicle_model import Fuel, VehicleKind, VehicleModel
from app.contexts.vehicles.ports.repositories import (
    ModelFilters,
    UnitFilters,
    VehiclesTransaction,
)
from app.shared.audit import AuditEntry
from app.shared.errors import ConflictError, NotFoundError, ValidationError
from app.shared.pagination import Page

pytestmark = pytest.mark.usefixtures("no_initial_models")

Saved = Callable[[], dict[str, list[sa.Row]]]


@pytest.fixture
def vehicles(container: Container) -> VehiclesTransaction:
    return container.vehicles_transaction


@pytest.fixture
def workshop_id(container: Container) -> str:
    workshop = Workshop.create("Taller Norte", NOW)
    with container.identity_transaction() as store:
        store.workshops.add(workshop)
    return workshop.id


# --- Modelos: consultar


@pytest.mark.parametrize(
    "model",
    [
        a_model(kind=VehicleKind.MOTORCYCLE, engine_code="M57-D30", fuel=Fuel.OTHER),
        a_model(year_to=None, displacement_cc=None, power_cv=None, engine_code="ALH"),
    ],
    ids=["complete", "minimum"],
)
def test_model_is_read_as_it_was_saved(vehicles: VehiclesTransaction, model: VehicleModel) -> None:
    add(vehicles, model)

    with vehicles() as store:
        assert store.models.get(model.id) == model
        assert store.models.find_same(replace(model, id="otro", name="ibi za")) == model
        assert store.models.get("no-existe") is None
        assert store.models.find_same(a_model(power_cv=110)) is None


@pytest.mark.parametrize("kind", list(VehicleKind))
@pytest.mark.parametrize("fuel", list(Fuel))
def test_every_kind_and_fuel_can_be_saved(
    vehicles: VehiclesTransaction, kind: VehicleKind, fuel: Fuel
) -> None:
    model = a_model(kind=kind, fuel=fuel, displacement_cc=None, engine_code="ALH")
    add(vehicles, model)

    assert list_models(vehicles) == [model]


def test_models_are_listed_by_brand_name_and_first_year(vehicles: VehiclesTransaction) -> None:
    """AC-006."""
    expected = [
        a_model(brand="Alfa Romeo", name="33"),
        a_model(brand="Ávila", name="Uno"),
        a_model(brand="BMW", name="Serie 3"),
        a_model(brand="SEAT", name="Córdoba"),
        a_model(brand="SEAT", name="Ibiza", year_from=1993),
        a_model(brand="SEAT", name="Ibiza", year_from=1999),
        a_model(brand="SEAT", name="Ibiza", year_from=1999, engine_code="ALH"),
    ]
    add(vehicles, *reversed(expected))

    assert list_models(vehicles) == expected


@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        (ModelFilters(text="IBIZA seat"), ["Ibiza", "Ibiza+"]),
        (ModelFilters(text="  íbi-za "), ["Ibiza", "Ibiza+"]),
        (ModelFilters(text="ibiza+"), ["Ibiza+"]),
        (ModelFilters(text="grand picasso"), ["C4 Grand-Picasso"]),
        (ModelFilters(text="c4grandpicasso"), ["C4 Grand-Picasso"]),
        (ModelFilters(text="m57d30"), ["Serie 3"]),
        (ModelFilters(text="seat serie"), []),
        (ModelFilters(text="s%t"), []),
        (ModelFilters(text="s_at"), []),
        (ModelFilters(brand="citroen"), ["C4 Grand-Picasso"]),
        (ModelFilters(brand="sea"), []),
        (ModelFilters(brand="%"), []),
        (ModelFilters(kind=VehicleKind.VAN), ["C4 Grand-Picasso"]),
        (ModelFilters(kind=VehicleKind.CAR, brand="Seat", text="+"), ["Ibiza+"]),
        (ModelFilters(kind=VehicleKind.VAN, brand="Seat"), []),
        (ModelFilters(text="% _ ' \""), ["Serie 3", "C4 Grand-Picasso", "Ibiza", "Ibiza+"]),
    ],
)
def test_models_can_be_filtered(
    vehicles: VehiclesTransaction, filters: ModelFilters, expected: list[str]
) -> None:
    """AC-006 y AC-114."""
    add(
        vehicles,
        a_model(),
        a_model(name="Ibiza+"),
        a_model(brand="Citroën", name="C4 Grand-Picasso", kind=VehicleKind.VAN),
        a_model(brand="BMW", name="Serie 3", engine_code="M57-D30"),
    )

    assert [model.name for model in list_models(vehicles, filters)] == expected


def test_models_are_listed_in_pages(vehicles: VehiclesTransaction) -> None:
    """AC-112: iguales en todo lo que se ve al ordenar."""
    models = [a_model(power_cv=power) for power in range(90, 97)]
    add(vehicles, *models)

    with vehicles() as store:
        pages = [store.models.list_page(ALL, Page(3, offset)) for offset in (0, 3, 6, 9)]

    assert [len(page.items) for page in pages] == [3, 3, 1, 0]
    assert {page.total for page in pages} == {7}
    assert {model.id for page in pages for model in page.items} == {model.id for model in models}


def test_each_brand_is_listed_once(vehicles: VehiclesTransaction) -> None:
    """AC-007."""
    add(vehicles, a_model(), a_model(name="León"), a_model(brand="Ávila"), a_model(brand="BMW"))

    with vehicles() as store:
        brands = store.models.list_brands(Page(limit=2))
        rest = store.models.list_brands(Page(limit=2, offset=2))

    assert (list(brands.items), brands.total) == (["Ávila", "BMW"], 3)
    assert (list(rest.items), rest.total) == (["SEAT"], 3)


# --- Modelos: guardar


@pytest.mark.parametrize("name", ["IBIZA", "Ibi-za"])
def test_same_model_is_a_conflict(vehicles: VehiclesTransaction, saved: Saved, name: str) -> None:
    """AC-101 y AC-106, aunque nadie lo hubiera comprobado antes."""
    other = a_model(power_cv=110)
    add(vehicles, a_model(year_to=None), other)
    before = saved()

    with pytest.raises(ConflictError, match="Ese modelo ya existe"):
        add(vehicles, a_model(name=name, year_to=None))
    with pytest.raises(ConflictError, match="Ese modelo ya existe"), vehicles() as store:
        store.models.update(replace(other, name=name, year_to=None, power_cv=90))

    assert saved() == before


def test_model_can_be_corrected(vehicles: VehiclesTransaction) -> None:
    """AC-008. Tambien lo que se usa para buscarlo."""
    model, other = a_model(), a_model(name="León")
    add(vehicles, model, other)
    corrected = replace(model, brand="Cupra", name="Formentor", engine_code="DNF", year_to=None)

    with vehicles() as store:
        store.models.update(corrected)

    assert list_models(vehicles) == [corrected, other]
    assert list_models(vehicles, ModelFilters(text="cupra formentor dnf")) == [corrected]


def test_brand_is_found_and_renamed_however_it_is_written(vehicles: VehiclesTransaction) -> None:
    """AC-103 y AC-104."""
    add(vehicles, a_model(brand="Citroen"), a_model(brand="Citroen", name="C3"), a_model())

    with vehicles() as store:
        assert store.models.find_brand("CITROËN") == "Citroen"
        assert store.models.find_brand("Citro") is None
        store.models.rename_brand("Citroën")

    assert [model.brand for model in list_models(vehicles)] == ["Citroën", "Citroën", "SEAT"]


def test_deleted_model_can_be_created_again(vehicles: VehiclesTransaction) -> None:
    """AC-009."""
    model, other = a_model(), a_model(name="León")
    add(vehicles, model, other)

    with vehicles() as store:
        store.models.delete(model.id)

    assert list_models(vehicles) == [other]
    add(vehicles, a_model())


@pytest.mark.parametrize("is_archived", [False, True])
def test_model_with_cars_is_not_deleted(
    vehicles: VehiclesTransaction, workshop_id: str, saved: Saved, is_archived: bool
) -> None:
    """AC-204."""
    model = a_model()
    add(vehicles, model, a_unit(workshop_id, model, is_archived=is_archived))
    before = saved()

    with pytest.raises(ConflictError, match="Hay coches de este modelo"), vehicles() as store:
        store.models.delete(model.id)

    assert saved() == before


def test_unknown_model_is_not_found(vehicles: VehiclesTransaction, saved: Saved) -> None:
    """AC-207."""
    add(vehicles, a_model())
    before = saved()

    with pytest.raises(NotFoundError, match="No se encontró el modelo"), vehicles() as store:
        store.models.update(a_model(name="León"))
    with pytest.raises(NotFoundError, match="No se encontró el modelo"), vehicles() as store:
        store.models.delete("no-existe")

    assert saved() == before


def test_other_integrity_errors_are_not_disguised(vehicles: VehiclesTransaction) -> None:
    model = a_model()
    add(vehicles, model)

    with pytest.raises(IntegrityError, match=r"vehicle_model\.id"):
        add(vehicles, replace(model, name="León"))


# --- Coches


def test_car_is_read_as_it_was_saved(vehicles: VehiclesTransaction, workshop_id: str) -> None:
    """AC-002 y AC-003."""
    model = a_model()
    minimum = a_unit(workshop_id, model)
    complete = a_unit(
        workshop_id,
        model,
        alias="Otro",
        plate="0000BBB",
        vin=VIN,
        year=2001,
        mileage_km=214_000,
        color="Rojo",
        notes="Uno\n\ndos",
        is_archived=True,
    )
    add(vehicles, model, minimum, complete)

    with vehicles() as store:
        assert store.units.get(workshop_id, minimum.id) == minimum
        assert store.units.get(workshop_id, complete.id) == complete
        assert store.units.find_by_vin(workshop_id, VIN) == complete
        assert store.units.get(workshop_id, "no-existe") is None
        assert store.units.find_by_vin(workshop_id, "ZZZTEST0000000002") is None


def test_cars_are_filtered_and_listed_by_alias(
    vehicles: VehiclesTransaction, workshop_id: str
) -> None:
    """AC-005 y AC-006."""
    ibiza, leon = a_model(), a_model(name="León")
    old = a_unit(workshop_id, ibiza, alias="Antiguo", is_archived=True)
    cars = [
        a_unit(workshop_id, model, alias=alias)
        for alias, model in (("azul", ibiza), ("Blanco", leon), ("coche", ibiza))
    ]
    add(vehicles, ibiza, leon, old, *reversed(cars))

    assert list_units(vehicles, workshop_id) == cars
    assert list_units(vehicles, workshop_id, UnitFilters(model_id=ibiza.id)) == [cars[0], cars[2]]
    assert list_units(vehicles, workshop_id, UnitFilters(is_archived=True)) == [old]
    assert list_units(vehicles, workshop_id, UnitFilters(is_archived=True, model_id=leon.id)) == []


def test_cars_with_the_same_alias_and_plate_are_listed_in_pages(
    vehicles: VehiclesTransaction, workshop_id: str
) -> None:
    """AC-109 y AC-112."""
    model = a_model()
    cars = [a_unit(workshop_id, model, plate="0000BBB") for _ in range(5)]
    add(vehicles, model, *cars)

    with vehicles() as store:
        pages = [store.units.list_page(workshop_id, ACTIVE, Page(2, at)) for at in (0, 2, 4)]

    assert {page.total for page in pages} == {5}
    assert {car.id for page in pages for car in page.items} == {car.id for car in cars}


@pytest.mark.parametrize("is_archived", [False, True])
def test_repeated_vin_is_a_conflict(
    vehicles: VehiclesTransaction, workshop_id: str, saved: Saved, is_archived: bool
) -> None:
    """AC-108, aunque nadie lo hubiera comprobado antes."""
    model = a_model()
    other = a_unit(workshop_id, model)
    add(vehicles, model, a_unit(workshop_id, model, vin=VIN, is_archived=is_archived), other)
    before = saved()

    with pytest.raises(ConflictError) as added:
        add(vehicles, a_unit(workshop_id, model, vin=VIN))
    with pytest.raises(ConflictError) as changed, vehicles() as store:
        store.units.update(replace(other, vin=VIN))

    assert added.value.details == changed.value.details == {"fields": ["vin"]}
    assert VIN not in added.value.message
    assert saved() == before


def test_car_needs_a_model_that_exists(
    vehicles: VehiclesTransaction, workshop_id: str, saved: Saved
) -> None:
    """AC-207."""
    model = a_model()
    car = a_unit(workshop_id, model)
    add(vehicles, model, car)
    before = saved()

    with pytest.raises(ValidationError) as added:
        add(vehicles, a_unit(workshop_id, a_model()))
    with pytest.raises(ValidationError) as changed, vehicles() as store:
        store.units.update(replace(car, model_id="no-existe"))
    with pytest.raises(ValidationError) as replaced, vehicles() as store:
        store.replacement.replace_model(model.id, "no-existe")

    for error in (added, changed, replaced):
        assert error.value.message == "El modelo elegido no existe"
        assert error.value.details == {"fields": ["model_id"]}
    assert saved() == before


def test_car_can_be_changed(vehicles: VehiclesTransaction, workshop_id: str) -> None:
    """AC-004 y AC-005."""
    model = a_model()
    car, other = a_unit(workshop_id, model, vin=VIN, plate="0000BBB"), a_unit(workshop_id, model)
    add(vehicles, model, car, other)
    changed = replace(car, plate=None, mileage_km=215_300, is_archived=True)

    with vehicles() as store:
        store.units.update(changed)

    assert list_units(vehicles, workshop_id) == [other]
    assert list_units(vehicles, workshop_id, UnitFilters(is_archived=True)) == [changed]


def test_change_and_its_record_go_together(vehicles: VehiclesTransaction, saved: Saved) -> None:
    """AC-209."""
    model = a_model()
    add(vehicles, model)
    before = saved()
    entry = AuditEntry("vehicle_model.deleted", model.id, "ana", None, NOW)

    with pytest.raises(RuntimeError), vehicles() as store:
        store.models.delete(model.id)
        store.audit.record(entry)
        raise RuntimeError("fallo simulado")
    assert saved() == before

    with vehicles() as store:
        store.models.delete(model.id)
        store.audit.record(entry)
    assert saved()["vehicle_model"] == []
    assert [row.action for row in saved()["audit_log"]] == ["vehicle_model.deleted"]


def test_reading_does_not_wait_for_whoever_is_writing(
    container: Container, vehicles: VehiclesTransaction
) -> None:
    model = a_model()
    add(vehicles, model)

    with vehicles() as store:
        store.models.delete(model.id)
        with container.vehicles_reading() as reading:
            assert reading.models.get(model.id) == model
