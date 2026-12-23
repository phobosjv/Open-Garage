"""Clientes sin pasar por HTTP: permisos, anotaciones y transacciones."""

from __future__ import annotations

from collections.abc import Callable
from typing import NamedTuple

import pytest
import sqlalchemy as sa
from identity_support import FakeClock, at_once
from vehicles_support import a_model, a_unit, add

from app.container import Container
from app.contexts.customers.domain.customer import Customer
from app.contexts.identity.domain.account import Account
from app.contexts.vehicles.domain.vehicle_unit import VehicleUnit
from app.platform.audit import SqlAuditLog
from app.shared.errors import NotFoundError, PermissionDeniedError, ValidationError
from app.shared.pagination import Page
from app.shared.principal import Principal, Role

ADMIN = Principal("ana", "norte", Role.ADMIN)
Saved = Callable[[], dict[str, list[sa.Row]]]


class Garage(NamedTuple):
    owner: Principal
    customer: Customer
    car: VehicleUnit


@pytest.fixture
def garage(app_container: Container, paco: Account) -> Garage:
    """El taller de Paco, con un cliente y su coche."""
    owner = Principal(paco.id, paco.workshop_id, Role.OWNER)
    customer = app_container.customers.create(owner, name="Lola", phone="600000000")
    model = a_model(name="Inventado")
    car = a_unit(owner.workshop_id, model, customer_id=customer.id)
    add(app_container.vehicles_transaction, model, car)
    return Garage(owner, customer, car)


def test_only_the_owner_deletes_a_customer(
    app_container: Container, saved: Saved, garage: Garage
) -> None:
    """AC-201, aunque una ruta olvidara exigir el rol."""
    before = saved()

    with pytest.raises(PermissionDeniedError):
        app_container.customers.delete(
            Principal("lola", garage.owner.workshop_id, Role.USER), garage.customer.id
        )

    assert saved() == before


def test_nothing_changes_if_the_deletion_cannot_be_recorded(
    app_container: Container, saved: Saved, garage: Garage, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-208: sus coches siguen siendo suyos."""

    def fail(*_: object) -> None:
        raise RuntimeError("fallo simulado")

    before = saved()
    monkeypatch.setattr(SqlAuditLog, "record", fail)

    with pytest.raises(RuntimeError):
        app_container.customers.delete(garage.owner, garage.customer.id)

    assert saved() == before


def test_only_the_deletion_is_recorded(
    app_container: Container, clock: FakeClock, saved: Saved, garage: Garage
) -> None:
    """AC-209."""
    owner, customer, _ = garage
    app_container.customers.change(owner, customer.id, {"notes": "Llamar por la tarde"})
    assert saved()["audit_log"] == []

    clock.advance(minutes=1)
    app_container.customers.delete(owner, customer.id)

    [row] = saved()["audit_log"]
    assert (row.action, row.target_id) == ("customer.deleted", customer.id)
    assert (row.actor_account_id, row.workshop_id) == (owner.account_id, owner.workshop_id)
    assert row.occurred_at == clock()


def test_admin_does_not_reach_the_customers_of_others(
    app_container: Container, saved: Saved, garage: Garage
) -> None:
    """AC-202."""
    before = saved()
    customers = app_container.customers

    assert customers.list_page(ADMIN, Page()).items == []
    with pytest.raises(NotFoundError):
        customers.get(ADMIN, garage.customer.id)
    with pytest.raises(NotFoundError):
        customers.change(ADMIN, garage.customer.id, {"name": "Mio"})
    with pytest.raises(NotFoundError):
        customers.delete(ADMIN, garage.customer.id)

    assert saved() == before


@pytest.mark.parametrize("attempt", range(5))
def test_deleting_a_customer_while_a_car_is_given_to_them(
    app_container: Container, saved: Saved, garage: Garage, attempt: int
) -> None:
    """AC-106: gane quien gane, ningun coche se queda con un cliente que no existe."""
    owner, customer, car = garage
    app_container.vehicle_units.change(owner, car.id, {"customer_id": None})

    def delete() -> str:
        app_container.customers.delete(owner, customer.id)
        return "deleted"

    def give() -> str:
        try:
            app_container.vehicle_units.change(owner, car.id, {"customer_id": customer.id})
        except ValidationError:
            return "refused"
        return "given"

    actions = iter([delete, give] if attempt % 2 else [give, delete])
    results = set(at_once(2, lambda: next(actions)()))

    assert results in ({"deleted", "given"}, {"deleted", "refused"})
    assert saved()["customer"] == []
    assert [row.customer_id for row in saved()["vehicle_unit"]] == [None]
