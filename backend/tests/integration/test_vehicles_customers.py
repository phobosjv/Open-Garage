"""El cliente de un coche y la eliminacion definitiva, con SQLite real (E18)."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import replace

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from vehicles_support import NOW, VIN, a_model, a_unit, add, list_units

from app.config import Settings
from app.container import Container
from app.contexts.customers.domain.customer import Customer
from app.contexts.identity.domain.workshop import Workshop
from app.contexts.vehicles.domain.vehicle_model import VehicleModel
from app.contexts.vehicles.domain.vehicle_unit import VehicleUnit
from app.contexts.vehicles.ports.repositories import UnitFilters, VehiclesTransaction
from app.platform.migrations import ALEMBIC_DIR, migrate
from app.shared.errors import NotFoundError, ValidationError

Saved = Callable[[], dict[str, list[sa.Row]]]


@pytest.fixture
def vehicles(container: Container) -> VehiclesTransaction:
    return container.vehicles_transaction


@pytest.fixture
def model(vehicles: VehiclesTransaction) -> VehicleModel:
    model = a_model(name="Inventado")
    add(vehicles, model)
    return model


def _workshop_with_customer(container: Container, name: str) -> Customer:
    workshop = Workshop.create(name, NOW)
    customer = Customer.create(workshop.id, NOW, name="Paco")
    with container.identity_transaction() as identity:
        identity.workshops.add(workshop)
    with container.customers_transaction() as store:
        store.customers.add(customer)
    return customer


@pytest.fixture
def paco(container: Container) -> Customer:
    return _workshop_with_customer(container, "Taller Norte")


@pytest.fixture
def foreign(container: Container) -> Customer:
    return _workshop_with_customer(container, "Taller Sur")


def test_car_keeps_its_customer(
    vehicles: VehiclesTransaction, model: VehicleModel, paco: Customer
) -> None:
    """AC-005, AC-006 y AC-104."""
    owned = a_unit(paco.workshop_id, model, alias="Suyo", customer_id=paco.id)
    other = a_unit(paco.workshop_id, model, alias="Otro")
    add(vehicles, owned, other)
    his = UnitFilters(customer_id=paco.id)

    assert list_units(vehicles, paco.workshop_id) == [other, owned]
    assert list_units(vehicles, paco.workshop_id, his) == [owned]

    archived = replace(owned, is_archived=True)
    with vehicles() as store:
        store.units.update(archived)
        store.units.update(replace(other, customer_id=paco.id))
    assert list_units(vehicles, paco.workshop_id, replace(his, is_archived=True)) == [archived]
    assert list_units(vehicles, paco.workshop_id, his) == [replace(other, customer_id=paco.id)]

    with vehicles() as store:
        store.units.update(other)
    assert list_units(vehicles, paco.workshop_id, his) == []


def test_unknown_customer_and_one_of_another_workshop_get_the_same_answer(
    vehicles: VehiclesTransaction,
    model: VehicleModel,
    paco: Customer,
    foreign: Customer,
    saved: Saved,
) -> None:
    """AC-204 (WKS-R004)."""
    car = a_unit(paco.workshop_id, model)
    add(vehicles, car)
    before = saved()

    for customer_id in (foreign.id, "no-existe"):
        with pytest.raises(ValidationError) as added:
            add(vehicles, a_unit(paco.workshop_id, model, customer_id=customer_id))
        with pytest.raises(ValidationError) as changed, vehicles() as store:
            store.units.update(replace(car, customer_id=customer_id))
        for error in (added, changed):
            assert error.value.message == "El cliente elegido no existe"
            assert error.value.details == {"fields": ["customer_id"]}

    assert saved() == before


def test_wrong_model_is_not_blamed_on_the_customer(
    vehicles: VehiclesTransaction, model: VehicleModel, paco: Customer
) -> None:
    """La base de datos no dice cual de los dos falta."""
    car = a_unit(paco.workshop_id, model, customer_id=paco.id)

    with pytest.raises(ValidationError, match="El modelo elegido no existe"):
        add(vehicles, replace(car, model_id="no-existe"))


def test_deleted_car_is_gone_and_its_vin_is_free(
    container: Container, vehicles: VehiclesTransaction, model: VehicleModel, paco: Customer
) -> None:
    """AC-012."""
    car, other = (a_unit(paco.workshop_id, model, customer_id=paco.id) for _ in range(2))
    car = replace(car, vin=VIN)
    add(vehicles, car, other)

    with vehicles() as store:
        store.units.delete(paco.workshop_id, car.id)

    assert list_units(vehicles, paco.workshop_id) == [other]
    add(vehicles, a_unit(paco.workshop_id, model, vin=VIN))
    with container.customers_transaction() as store:
        assert store.customers.get(paco.workshop_id, paco.id) == paco


def test_car_of_another_workshop_cannot_be_deleted(
    vehicles: VehiclesTransaction,
    model: VehicleModel,
    paco: Customer,
    foreign: Customer,
    saved: Saved,
) -> None:
    """AC-212: igual que uno que no existe (TEST-R010)."""
    theirs = a_unit(foreign.workshop_id, model, is_archived=True)
    add(vehicles, theirs)
    before = saved()

    for unit_id in (theirs.id, "no-existe"):
        with pytest.raises(NotFoundError, match="No se encontró el coche"), vehicles() as store:
            store.units.delete(paco.workshop_id, unit_id)

    assert saved() == before


# --- Migracion


def _previous_installation(settings: Settings) -> tuple[Config, VehicleUnit]:
    """La version anterior, con un coche. Se escribe con SQL: el codigo ya es el nuevo."""
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    config.set_main_option("sqlalchemy.url", settings.database_url)
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    command.upgrade(config, "0005")
    with closing(sqlite3.connect(settings.database_path)) as db:
        [model_id] = db.execute("SELECT id FROM vehicle_model LIMIT 1").fetchone()
        db.execute(
            "INSERT INTO workshop VALUES ('norte', 'Taller Norte', 1, '2026-12-22 10:00:00')"
        )
        db.execute(
            "INSERT INTO vehicle_unit VALUES ('coche', 'norte', ?, 'Ibiza rojo', '0000BBB', ?,"
            " 2001, 214000, 'Rojo', 'Pierde aceite', 1, '2026-12-22 10:00:00.000000')",
            (model_id, VIN),
        )
        db.commit()
    return config, VehicleUnit(
        id="coche",
        workshop_id="norte",
        model_id=model_id,
        alias="Ibiza rojo",
        plate="0000BBB",
        vin=VIN,
        year=2001,
        mileage_km=214_000,
        color="Rojo",
        notes="Pierde aceite",
        is_archived=True,
        created_at=NOW,
    )


def _tables_and_indexes(settings: Settings) -> list[str]:
    with closing(sqlite3.connect(settings.database_path)) as db:
        return sorted(name for (name,) in db.execute("SELECT name FROM sqlite_master"))


def test_previous_cars_keep_their_data_and_have_no_customer(settings: Settings) -> None:
    """AC-107."""
    _, car = _previous_installation(settings)

    migrate(settings)

    container = Container(settings)
    with container.vehicles_reading() as store:
        assert store.units.get("norte", "coche") == car
    container.engine.dispose()


def test_migration_can_be_undone_without_losing_cars(settings: Settings) -> None:
    config, car = _previous_installation(settings)
    before = _tables_and_indexes(settings)
    migrate(settings)

    command.downgrade(config, "0005")

    assert _tables_and_indexes(settings) == before
    with closing(sqlite3.connect(settings.database_path)) as db:
        assert db.execute("SELECT id, vin FROM vehicle_unit").fetchall() == [(car.id, car.vin)]
