"""Talleres: nombre y quien puede administrarlos (IDN-R003, IDN-R008)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

import pytest

from app.contexts.identity.domain.workshop import Workshop
from app.shared.errors import ConflictError, PermissionDeniedError, ValidationError
from app.shared.principal import Principal, Role

NOW = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
ADMIN = Principal(account_id="admin", workshop_id="taller-del-admin", role=Role.ADMIN)

Operation = Callable[[Workshop, Principal], Workshop]
OPERATIONS: dict[str, Operation] = {
    "rename": lambda workshop, actor: workshop.renamed_by(actor, "Otro nombre"),
    "deactivate": lambda workshop, actor: workshop.deactivated_by(actor),
    "reactivate": lambda workshop, actor: workshop.reactivated_by(actor),
}


@pytest.mark.parametrize("name", ["T", "Taller Sur", "ñ" * 80])
def test_new_workshop_is_active(name: str) -> None:
    workshop = Workshop.create(f"  {name} ", NOW)

    assert (workshop.name, workshop.is_active, workshop.created_at) == (name, True, NOW)


@pytest.mark.parametrize("name", ["", "   ", "a" * 81])
def test_invalid_name_is_rejected(name: str) -> None:
    with pytest.raises(ValidationError) as on_create:
        Workshop.create(name, NOW)
    with pytest.raises(ValidationError) as on_rename:
        Workshop.create("Taller Sur", NOW).renamed_by(ADMIN, name)

    assert on_create.value.details == on_rename.value.details == {"fields": ["name"]}


def test_admin_renames_a_workshop() -> None:
    workshop = Workshop.create("Taller Sur", NOW)

    renamed = workshop.renamed_by(ADMIN, " Taller Este ")

    assert (renamed.id, renamed.name) == (workshop.id, "Taller Este")


def test_admin_deactivates_and_reactivates_a_workshop() -> None:
    """AC-107."""
    original = Workshop.create("Taller Sur", NOW)

    deactivated = original.deactivated_by(ADMIN)

    assert not deactivated.is_active
    assert deactivated.reactivated_by(ADMIN) == original


def test_admin_cannot_deactivate_the_own_workshop() -> None:
    """AC-208: se quedaria sin poder entrar."""
    own = Workshop(id=ADMIN.workshop_id, name="Taller del admin", created_at=NOW)

    with pytest.raises(ConflictError):
        own.deactivated_by(ADMIN)


@pytest.mark.parametrize("operation", OPERATIONS.values(), ids=OPERATIONS)
@pytest.mark.parametrize("role", [Role.OWNER, Role.USER])
def test_only_the_admin_manages_workshops(operation: Operation, role: Role) -> None:
    """AC-203: ni siquiera el responsable del propio taller."""
    workshop = Workshop.create("Taller Sur", NOW)
    member = Principal(account_id="alguien", workshop_id=workshop.id, role=role)

    with pytest.raises(PermissionDeniedError):
        operation(workshop, member)
