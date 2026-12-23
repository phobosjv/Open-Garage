"""Aislamiento de los clientes entre dos talleres (TEST-R010, ADR-0012)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from vehicles_support import NOW, a_model, a_unit, add

from app.container import Container
from app.contexts.customers.domain.customer import Customer
from app.contexts.customers.ports.repositories import CustomersTransaction
from app.contexts.identity.domain.workshop import Workshop
from app.contexts.vehicles.domain.vehicle_unit import VehicleUnit
from app.contexts.vehicles.ports.repositories import UnitFilters
from app.platform.db import unit_of_work
from app.shared.errors import NotFoundError
from app.shared.pagination import Page

Saved = Callable[[], dict[str, list[sa.Row]]]
Neighbours = dict[str, tuple[Customer, VehicleUnit]]


@pytest.fixture
def customers(container: Container) -> CustomersTransaction:
    return container.customers_transaction


@pytest.fixture
def neighbours(container: Container, customers: CustomersTransaction) -> Neighbours:
    """Dos talleres, cada uno con un cliente que se llama igual y su coche."""
    model = a_model(name="Inventado")
    add(container.vehicles_transaction, model)
    found: Neighbours = {}
    for name in ("Norte", "Sur"):
        workshop = Workshop.create(f"Taller {name}", NOW)
        customer = Customer.create(workshop.id, NOW, name="Paco", phone="600000000")
        car = a_unit(workshop.id, model, customer_id=customer.id)
        with container.identity_transaction() as identity:
            identity.workshops.add(workshop)
        with customers() as store:
            store.customers.add(customer)
        add(container.vehicles_transaction, car)
        found[name] = (customer, car)
    return found


def test_each_workshop_only_reads_its_own(
    customers: CustomersTransaction, neighbours: Neighbours
) -> None:
    """AC-202."""
    north, south = neighbours["Norte"][0], neighbours["Sur"][0]

    with customers() as store:
        for own, foreign in ((north, south), (south, north)):
            assert store.customers.get(own.workshop_id, own.id) == own
            assert store.customers.get(own.workshop_id, foreign.id) is None
            listed = store.customers.list_page(own.workshop_id, Page())
            assert (listed.items, listed.total) == ([own], 1)


def test_customer_of_another_workshop_cannot_be_changed_or_deleted(
    customers: CustomersTransaction, neighbours: Neighbours, saved: Saved
) -> None:
    """AC-202: tampoco se puede traer al taller propio."""
    before = saved()
    north, south = neighbours["Norte"][0], neighbours["Sur"][0]

    with pytest.raises(NotFoundError, match="No se encontró el cliente"), customers() as store:
        store.customers.update(replace(south, workshop_id=north.workshop_id))
    with pytest.raises(NotFoundError, match="No se encontró el cliente"), customers() as store:
        store.customers.delete(north.workshop_id, south.id)

    assert saved() == before


def test_releasing_does_not_reach_another_workshop(
    customers: CustomersTransaction, neighbours: Neighbours, saved: Saved
) -> None:
    before = saved()

    with customers() as store:
        store.vehicles.release(neighbours["Norte"][0].workshop_id, neighbours["Sur"][0].id)

    assert saved() == before


def test_cars_of_a_customer_of_another_workshop_are_not_listed(
    container: Container, neighbours: Neighbours
) -> None:
    """AC-204."""
    (paco, car), (foreign, _) = neighbours["Norte"], neighbours["Sur"]

    with container.vehicles_reading() as store:
        own = store.units.list_page(paco.workshop_id, UnitFilters(customer_id=paco.id), Page())
        other = store.units.list_page(paco.workshop_id, UnitFilters(customer_id=foreign.id), Page())

    assert (own.items, other.items) == ([car], [])


def test_database_rejects_a_customer_of_another_workshop(
    container: Container, neighbours: Neighbours, saved: Saved
) -> None:
    """AC-204 (CUS-R003): aunque se escriba por otra via."""
    before = saved()
    foreign, car = neighbours["Sur"][0], neighbours["Norte"][1]

    with (
        pytest.raises(IntegrityError, match="FOREIGN KEY"),
        unit_of_work(container.session_factory) as session,
    ):
        session.execute(
            sa.text("UPDATE vehicle_unit SET customer_id = :customer WHERE id = :car"),
            {"customer": foreign.id, "car": car.id},
        )

    assert saved() == before
