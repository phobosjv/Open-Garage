"""Anotaciones: datos validos y fecha del ultimo cambio (DOC-R015)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.contexts.documents.domain.annotation import Annotation, AnnotationChanges
from app.shared.errors import PermissionDeniedError, ValidationError
from app.shared.principal import Principal, Role

NOW = datetime(2026, 12, 23, tzinfo=UTC)
LATER = NOW + timedelta(days=1)
TORQUE = Annotation.create("taller-a", "frenos", "lola", NOW, text="El par es 90 Nm", page=42)

BAD_TEXT = "La anotación debe tener entre 1 y 4000 caracteres"
BAD_PAGE = "La página debe estar entre 1 y 99999"


def test_text_is_enough() -> None:
    """AC-012."""
    annotation = Annotation.create("taller-a", "frenos", "lola", NOW, text=" Uno\n\n  dos \n")

    assert annotation == Annotation(
        id=annotation.id,
        workshop_id="taller-a",
        document_id="frenos",
        author_id="lola",
        text="Uno\n\n  dos",
        page=None,
        created_at=NOW,
        updated_at=None,
    )


def test_change_says_when_it_was_made() -> None:
    """AC-013."""
    changed = TORQUE.changed({"text": "El par es 95 Nm", "page": None}, LATER)

    assert (changed.text, changed.page) == ("El par es 95 Nm", None)
    assert (changed.created_at, changed.updated_at) == (NOW, LATER)
    assert (changed.id, changed.author_id) == (TORQUE.id, "lola")


def test_annotation_that_stays_the_same_is_not_modified() -> None:
    assert TORQUE.changed({"text": " El par es 90 Nm ", "page": 42}, LATER) == TORQUE


@pytest.mark.parametrize("changes", [{"text": "a" * 4_000}, {"text": "?"}, {"page": 99_999}])
def test_values_at_the_limit_are_valid(changes: AnnotationChanges) -> None:
    changed = TORQUE.changed(changes, LATER)

    assert {field: getattr(changed, field) for field in changes} == changes


@pytest.mark.parametrize(
    ("changes", "message", "field"),
    [
        ({"text": " \n "}, BAD_TEXT, "text"),
        ({"text": "a" * 4_001}, BAD_TEXT, "text"),
        ({"page": 0}, BAD_PAGE, "page"),
        ({"page": 100_000}, BAD_PAGE, "page"),
    ],
)
def test_invalid_values_are_rejected(changes: AnnotationChanges, message: str, field: str) -> None:
    """AC-213."""
    with pytest.raises(ValidationError) as rejected:
        TORQUE.changed(changes, LATER)

    assert (rejected.value.message, rejected.value.details) == (message, {"fields": [field]})


def test_text_is_not_shown_in_a_log() -> None:
    """AC-216."""
    assert TORQUE.id in repr(TORQUE)
    assert "90 Nm" not in repr(TORQUE)


@pytest.mark.parametrize(
    ("account", "role", "can_change", "can_delete"),
    [
        ("lola", Role.USER, True, True),
        ("luis", Role.USER, False, False),
        ("paco", Role.OWNER, False, True),
        ("ana", Role.ADMIN, False, True),
    ],
)
def test_who_changes_and_deletes_it(
    account: str, role: Role, can_change: bool, can_delete: bool
) -> None:
    """AC-014 y AC-212 (DOC-R015)."""
    actor = Principal(account, "taller-a", role)
    assert TORQUE.is_written_by(actor) is (account == "lola")

    for action, is_allowed in (
        (TORQUE.ensure_changeable_by, can_change),
        (TORQUE.ensure_deletable_by, can_delete),
    ):
        if is_allowed:
            action(actor)
        else:
            with pytest.raises(PermissionDeniedError):
                action(actor)
