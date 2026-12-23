"""Modelos y coches sin pasar por HTTP: permisos, anotaciones y transacciones."""

from __future__ import annotations

from collections.abc import Callable
from typing import NamedTuple

import pytest
import sqlalchemy as sa
from identity_support import FakeClock, at_once
from vehicles_support import VIN, a_model, a_unit, add

from app.container import Container
from app.contexts.identity.domain.account import Account
from app.contexts.vehicles.domain.vehicle_model import Fuel, VehicleKind, VehicleModel
from app.contexts.vehicles.domain.vehicle_unit import VehicleUnit
from app.platform.audit import SqlAuditLog
from app.shared.errors import ConflictError, NotFoundError, PermissionDeniedError
from app.shared.principal import Principal, Role

pytestmark = pytest.mark.usefixtures("no_initial_models")

ADMIN = Principal("ana", "norte", Role.ADMIN)
Saved = Callable[[], dict[str, list[sa.Row]]]


class Garage(NamedTuple):
    """Un modelo con un coche en el taller de Paco, y otro modelo sin coches."""

    used: VehicleModel
    free: VehicleModel
    car: VehicleUnit


@pytest.fixture
def garage(app_container: Container, paco: Account) -> Garage:
    used, free = a_model(), a_model(power_cv=110)
    car = a_unit(paco.workshop_id, used)
    add(app_container.vehicles_transaction, used, free, car)
    return Garage(used, free, car)


# Quien lo pide y con que.
Operation = Callable[[Container, Principal, Garage], object]


def _create(app: Container, actor: Principal, name: str = "Toledo") -> VehicleModel:
    return app.vehicle_models.create(
        actor,
        kind=VehicleKind.CAR,
        brand="SEAT",
        name=name,
        year_from=1999,
        fuel=Fuel.DIESEL,
        engine_code="ALH",
    )


CREATE: dict[str, Operation] = {"create": lambda app, actor, _: _create(app, actor)}
CORRECTIONS: dict[str, Operation] = {
    "change": lambda app, actor, garage: app.vehicle_models.change(
        actor, garage.used.id, {"power_cv": 105}
    ),
    "rename_brand": lambda app, actor, garage: app.vehicle_models.change(
        actor, garage.used.id, {"brand": "Seat"}
    ),
    "delete": lambda app, actor, garage: app.vehicle_models.delete(actor, garage.free.id, None),
    "replace": lambda app, actor, garage: app.vehicle_models.delete(
        actor, garage.used.id, garage.free.id
    ),
}
WRITES = CREATE | CORRECTIONS


@pytest.mark.parametrize("operation", CORRECTIONS.values(), ids=CORRECTIONS)
@pytest.mark.parametrize("role", [Role.USER, Role.OWNER])
def test_only_the_admin_corrects_the_models(
    app_container: Container, saved: Saved, garage: Garage, operation: Operation, role: Role
) -> None:
    """AC-201, aunque una ruta olvidara exigir el rol."""
    before = saved()

    with pytest.raises(PermissionDeniedError):
        operation(app_container, Principal("lola", "sur", role), garage)

    assert saved() == before


@pytest.mark.parametrize("operation", WRITES.values(), ids=WRITES)
def test_nothing_changes_if_it_cannot_be_recorded(
    app_container: Container,
    saved: Saved,
    garage: Garage,
    operation: Operation,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AC-209: tampoco los coches."""

    def fail(*_: object) -> None:
        raise RuntimeError("fallo simulado")

    before = saved()
    monkeypatch.setattr(SqlAuditLog, "record", fail)

    with pytest.raises(RuntimeError):
        operation(app_container, ADMIN, garage)

    assert saved() == before


def test_every_action_is_recorded_without_workshop(
    app_container: Container, clock: FakeClock, saved: Saved, garage: Garage
) -> None:
    """AC-110 y AC-210: cada minuto, una peticion. La que no cambia nada no se anota."""
    models = app_container.vehicle_models
    started = clock()
    created = _create(app_container, Principal("lola", "sur", Role.USER))
    for power in (150, 150):
        clock.advance(minutes=1)
        models.change(ADMIN, created.id, {"power_cv": power, "brand": "SEAT"})
    clock.advance(minutes=1)
    models.delete(ADMIN, created.id, garage.free.id)

    recorded = sorted(
        ((row.occurred_at - started).total_seconds() / 60, row.action, *row[2:4], row.target_id)
        for row in saved()["audit_log"]
    )
    assert recorded == [
        (0, "vehicle_model.created", "lola", None, created.id),
        (1, "vehicle_model.updated", "ana", None, created.id),
        (3, "vehicle_model.deleted", "ana", None, created.id),
    ]


def test_cars_are_not_recorded(app_container: Container, saved: Saved, garage: Garage) -> None:
    """Son el trabajo diario del taller, no administracion."""
    actor = Principal("paco", garage.car.workshop_id, Role.OWNER)
    app_container.vehicle_units.create(actor, alias="Otro", model_id=garage.used.id)
    app_container.vehicle_units.change(actor, garage.car.id, {"is_archived": True})

    assert saved()["audit_log"] == []


def _archived(app: Container, garage: Garage) -> Principal:
    """El coche ya archivado, y su responsable."""
    owner = Principal("paco", garage.car.workshop_id, Role.OWNER)
    app.vehicle_units.change(owner, garage.car.id, {"is_archived": True})
    return owner


def test_deleting_a_car_is_recorded_with_its_workshop(
    app_container: Container, clock: FakeClock, saved: Saved, garage: Garage
) -> None:
    """AC-012."""
    owner = _archived(app_container, garage)

    app_container.vehicle_units.delete(owner, garage.car.id)

    assert saved()["vehicle_unit"] == []
    [row] = saved()["audit_log"]
    assert (row.action, row.target_id) == ("vehicle_unit.deleted", garage.car.id)
    assert (row.actor_account_id, row.workshop_id) == ("paco", owner.workshop_id)
    assert row.occurred_at == clock()


def test_car_is_not_deleted_without_the_role(
    app_container: Container, saved: Saved, garage: Garage
) -> None:
    """AC-212, aunque una ruta olvidara exigir el rol."""
    owner = _archived(app_container, garage)
    before = saved()

    with pytest.raises(PermissionDeniedError):
        app_container.vehicle_units.delete(
            Principal("lola", owner.workshop_id, Role.USER), garage.car.id
        )

    assert saved() == before


def test_car_is_not_deleted_if_it_cannot_be_recorded(
    app_container: Container, saved: Saved, garage: Garage, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-213."""

    def fail(*_: object) -> None:
        raise RuntimeError("fallo simulado")

    owner = _archived(app_container, garage)
    before = saved()
    monkeypatch.setattr(SqlAuditLog, "record", fail)

    with pytest.raises(RuntimeError):
        app_container.vehicle_units.delete(owner, garage.car.id)

    assert saved() == before


def test_admin_does_not_reach_the_cars_of_others(
    app_container: Container, saved: Saved, garage: Garage
) -> None:
    """AC-202."""
    before = saved()

    with pytest.raises(NotFoundError):
        app_container.vehicle_units.get(ADMIN, garage.car.id)
    with pytest.raises(NotFoundError):
        app_container.vehicle_units.change(ADMIN, garage.car.id, {"alias": "Mio"})

    assert saved() == before


def test_two_equal_models_at_once_leave_only_one(app_container: Container, saved: Saved) -> None:
    """AC-111."""

    def create() -> str:
        try:
            _create(app_container, ADMIN)
        except ConflictError:
            return "conflict"
        return "created"

    assert sorted(at_once(2, create)) == ["conflict", "created"]
    assert len(saved()["vehicle_model"]) == 1


def test_two_cars_at_once_with_the_same_vin_leave_only_one(
    app_container: Container, saved: Saved, garage: Garage
) -> None:
    """AC-111."""
    actor = Principal("paco", garage.car.workshop_id, Role.OWNER)

    def create() -> str:
        try:
            app_container.vehicle_units.create(
                actor, alias="Otro", model_id=garage.used.id, vin=VIN
            )
        except ConflictError:
            return "conflict"
        return "created"

    assert sorted(at_once(2, create)) == ["conflict", "created"]
    assert [row.vin for row in saved()["vehicle_unit"]].count(VIN) == 1
