"""Cambiar el arbol: permisos, anotaciones y transacciones, sin pasar por HTTP."""

from __future__ import annotations

from collections.abc import Callable

import pytest
import sqlalchemy as sa
from identity_support import FakeClock, at_once

from app.container import Container
from app.contexts.taxonomy.domain.category import Category, Destination
from app.platform.audit import SqlAuditLog
from app.shared.errors import ConflictError, PermissionDeniedError
from app.shared.principal import Principal, Role

ADMIN = Principal("ana", "norte", Role.ADMIN)
Saved = Callable[[], dict[str, list[sa.Row]]]
# Quien lo pide y la categoria afectada.
Operation = Callable[[Container, Principal, Category], object]

WRITES: dict[str, Operation] = {
    "create": lambda app, actor, target: app.categories.create(actor, "Correas", target.id),
    "rename": lambda app, actor, target: app.categories.change(actor, target.id, "Otra", None),
    "move": lambda app, actor, target: app.categories.change(
        actor, target.id, None, Destination(None)
    ),
    "delete": lambda app, actor, target: app.categories.delete(actor, target.id),
}
any_write = pytest.mark.parametrize("operation", WRITES.values(), ids=WRITES)


@pytest.fixture
def timing(app_container: Container) -> Category:
    with app_container.taxonomy_reading() as store:
        return next(each for each in store.categories.list_all() if each.name == "Distribución")


@any_write
@pytest.mark.parametrize("role", [Role.USER, Role.OWNER])
def test_only_the_admin_changes_the_tree(
    app_container: Container, saved: Saved, timing: Category, operation: Operation, role: Role
) -> None:
    """AC-201, aunque una ruta olvidara exigir el rol."""
    before = saved()

    with pytest.raises(PermissionDeniedError):
        operation(app_container, Principal("lola", "sur", role), timing)

    assert saved() == before


@any_write
def test_nothing_changes_if_it_cannot_be_recorded(
    app_container: Container,
    saved: Saved,
    timing: Category,
    operation: Operation,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AC-207."""

    def fail(*_: object) -> None:
        raise RuntimeError("fallo simulado")

    before = saved()
    monkeypatch.setattr(SqlAuditLog, "record", fail)

    with pytest.raises(RuntimeError):
        operation(app_container, ADMIN, timing)

    assert saved() == before


def test_every_action_is_recorded_without_names_or_workshop(
    app_container: Container, clock: FakeClock, saved: Saved, timing: Category
) -> None:
    """AC-106 y AC-208: cada minuto, una peticion. La que no cambia nada no se anota."""
    categories = app_container.categories
    started = clock()
    assert timing.parent_id is not None
    belts = categories.create(ADMIN, "Correas", timing.id)
    changes = [
        ("Cadenas", None),
        ("Cadenas", Destination(timing.id)),
        (None, Destination(timing.parent_id)),
        ("Correas", Destination(None)),
    ]
    for name, destination in changes:
        clock.advance(minutes=1)
        categories.change(ADMIN, belts.id, name, destination)
    clock.advance(minutes=1)
    categories.delete(ADMIN, belts.id)

    recorded = sorted(
        ((row.occurred_at - started).total_seconds() / 60, row.action, *row[2:4], row.target_id)
        for row in saved()["audit_log"]
    )
    assert recorded == [
        (minute, f"category.{action}", "ana", None, belts.id)
        for minute, action in [
            (0, "created"),
            (1, "renamed"),
            (3, "moved"),
            (4, "moved"),
            (4, "renamed"),
            (5, "deleted"),
        ]
    ]


def test_two_at_once_with_the_same_name_leave_only_one(
    app_container: Container, saved: Saved, timing: Category
) -> None:
    """AC-107."""

    def create() -> str:
        try:
            app_container.categories.create(ADMIN, "Correas", timing.id)
        except ConflictError:
            return "conflict"
        return "created"

    assert sorted(at_once(2, create)) == ["conflict", "created"]
    assert [row.name for row in saved()["category"]].count("Correas") == 1
