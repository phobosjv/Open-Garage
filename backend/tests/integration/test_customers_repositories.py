"""Repositorio de `customers` con SQLite real (TEST-R004)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

import pytest
import sqlalchemy as sa
from vehicles_support import NOW, a_model, a_unit, add

from app.container import Container
from app.contexts.customers.domain.customer import Customer
from app.contexts.customers.ports.repositories import CustomersTransaction
from app.contexts.identity.domain.workshop import Workshop
from app.shared.audit import AuditEntry
from app.shared.errors import NotFoundError
from app.shared.pagination import Page

Saved = Callable[[], dict[str, list[sa.Row]]]


@pytest.fixture
def customers(container: Container) -> CustomersTransaction:
    return container.customers_transaction


@pytest.fixture
def workshop_id(container: Container) -> str:
    workshop = Workshop.create("Taller Norte", NOW)
    with container.identity_transaction() as store:
        store.workshops.add(workshop)
    return workshop.id


def _add(customers: CustomersTransaction, *items: Customer) -> None:
    with customers() as store:
        for item in items:
            store.customers.add(item)


def test_customer_is_read_as_it_was_saved(
    customers: CustomersTransaction, workshop_id: str
) -> None:
    """AC-001 y AC-002."""
    minimum = Customer.create(workshop_id, NOW, name="Lola")
    complete = Customer.create(
        workshop_id, NOW, name="Paco, el del bar", phone="+34600000000", notes="Uno\n\ndos"
    )
    _add(customers, minimum, complete)

    with customers() as store:
        assert store.customers.get(workshop_id, minimum.id) == minimum
        assert store.customers.get(workshop_id, complete.id) == complete
        assert store.customers.get(workshop_id, "no-existe") is None


def test_customers_are_listed_by_name(customers: CustomersTransaction, workshop_id: str) -> None:
    """AC-004."""
    names = ["Álvaro", "Ana", "bruno", "Íñigo", "Zoe"]
    _add(customers, *(Customer.create(workshop_id, NOW, name=name) for name in reversed(names)))

    with customers() as store:
        page = store.customers.list_page(workshop_id, Page())

    assert ([customer.name for customer in page.items], page.total) == (names, 5)


def test_customers_with_the_same_name_are_listed_in_pages(
    customers: CustomersTransaction, workshop_id: str
) -> None:
    """AC-101 y AC-102."""
    twins = [Customer.create(workshop_id, NOW, name="Paco", phone="600000000") for _ in range(5)]
    _add(customers, *twins)

    with customers() as store:
        pages = [store.customers.list_page(workshop_id, Page(2, at)) for at in (0, 2, 4)]

    assert {page.total for page in pages} == {5}
    assert sorted(each.id for page in pages for each in page.items) == sorted(
        each.id for each in twins
    )


def test_customer_can_be_changed(customers: CustomersTransaction, workshop_id: str) -> None:
    """AC-003: tambien cambia de sitio en la lista."""
    ana, paco = (Customer.create(workshop_id, NOW, name=name) for name in ("Ana", "Paco"))
    _add(customers, ana, paco)
    changed = ana.changed({"name": "Zoe", "phone": "600000000"})

    with customers() as store:
        store.customers.update(changed)

        assert store.customers.list_page(workshop_id, Page()).items == [paco, changed]


def test_deleted_customer_is_gone(
    customers: CustomersTransaction, workshop_id: str, saved: Saved
) -> None:
    """AC-008 y AC-105."""
    ana, paco = (Customer.create(workshop_id, NOW, name=name) for name in ("Ana", "Paco"))
    _add(customers, ana, paco)

    with customers() as store:
        store.customers.delete(workshop_id, ana.id)
    assert [row.id for row in saved()["customer"]] == [paco.id]

    with pytest.raises(NotFoundError, match="No se encontró el cliente"), customers() as store:
        store.customers.delete(workshop_id, ana.id)


def test_unknown_customer_cannot_be_changed(
    customers: CustomersTransaction, workshop_id: str
) -> None:
    """AC-206."""
    unknown = Customer.create(workshop_id, NOW, name="Ana")

    with pytest.raises(NotFoundError, match="No se encontró el cliente"), customers() as store:
        store.customers.update(unknown)


def test_releasing_only_removes_that_customer_from_the_cars(
    container: Container, customers: CustomersTransaction, workshop_id: str
) -> None:
    """AC-007 (CUS-R006)."""
    ana, paco = (Customer.create(workshop_id, NOW, name=name) for name in ("Ana", "Paco"))
    _add(customers, ana, paco)
    model = a_model(name="Inventado")
    active = a_unit(workshop_id, model, customer_id=ana.id, plate="0000BBB", notes="Uno\ndos")
    archived = a_unit(workshop_id, model, customer_id=ana.id, is_archived=True)
    unrelated = a_unit(workshop_id, model, customer_id=paco.id)
    add(container.vehicles_transaction, model, active, archived, unrelated)

    with customers() as store:
        store.vehicles.release(workshop_id, ana.id)
        store.customers.delete(workshop_id, ana.id)

    with container.vehicles_reading() as reading:
        for car in (active, archived):
            assert reading.units.get(workshop_id, car.id) == replace(car, customer_id=None)
        assert reading.units.get(workshop_id, unrelated.id) == unrelated


def test_deletion_and_its_record_go_together(
    container: Container, customers: CustomersTransaction, workshop_id: str, saved: Saved
) -> None:
    """AC-208."""
    ana, model = Customer.create(workshop_id, NOW, name="Ana"), a_model(name="Inventado")
    _add(customers, ana)
    add(container.vehicles_transaction, model, a_unit(workshop_id, model, customer_id=ana.id))
    before = saved()

    with pytest.raises(RuntimeError), customers() as store:
        store.vehicles.release(workshop_id, ana.id)
        store.customers.delete(workshop_id, ana.id)
        store.audit.record(AuditEntry("customer.deleted", ana.id, "lola", workshop_id, NOW))
        raise RuntimeError("fallo simulado")

    assert saved() == before


def test_deleted_data_does_not_stay_in_the_file(
    container: Container, customers: CustomersTransaction, workshop_id: str
) -> None:
    """AC-211 (DATA-R014)."""
    private = ["NombreInventado", "nombreinventado", "+34600000123", "NotaInventada"]
    customer = Customer.create(
        workshop_id, NOW, name=private[0], phone=private[2], notes=private[3] * 100
    )
    _add(customers, customer)
    _recycle_auxiliary_file(container)
    assert _found_in_files(container, private) == private

    with customers() as store:
        store.customers.delete(workshop_id, customer.id)
    _recycle_auxiliary_file(container)

    assert _found_in_files(container, private) == []


def _recycle_auxiliary_file(container: Container) -> None:
    with container.engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.exec_driver_sql("PRAGMA query_only=OFF")
        assert connection.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)").one()[0] == 0


def _found_in_files(container: Container, texts: list[str]) -> list[str]:
    folder = container.settings.database_path.parent
    content = b"".join(path.read_bytes() for path in folder.glob("*.db*"))
    return [text for text in texts if text.encode() in content]
