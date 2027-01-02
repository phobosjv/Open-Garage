"""Las notas de un taller sobre un codigo, sin base de datos (OBD-R006, OBD-R007)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.contexts.obd.domain.note import TroubleCodeNote, TroubleCodeNoteNotFoundError
from app.contexts.obd.domain.values import CodeKey
from app.shared.errors import PermissionDeniedError, ValidationError
from app.shared.principal import Principal, Role

NOW = datetime(2027, 1, 2, 10, 0, tzinfo=UTC)
LATER = NOW + timedelta(hours=1)
KEY = CodeKey("P0300", "seat")
AUTHOR = Principal(account_id="lola", workshop_id="taller-1", role=Role.USER)


def _note(text: str = "En el Ibiza 6J suele ser la bobina del 3") -> TroubleCodeNote:
    return TroubleCodeNote.create("taller-1", KEY, AUTHOR.account_id, text, NOW)


def _someone(role: Role) -> Principal:
    return Principal(account_id="otra", workshop_id="taller-1", role=role)


def test_a_note_goes_with_the_code_and_the_brand() -> None:
    note = _note()

    assert note.key == KEY
    assert (note.code, note.brand_key) == ("P0300", "seat")
    assert note.workshop_id == "taller-1"
    assert note.author_id == "lola"
    assert note.created_at == NOW
    assert note.updated_at is None


def test_a_note_keeps_its_line_breaks() -> None:
    """AC-007."""
    note = _note("  Primero   la bobina.\n\nDespués, la bujía.  ")

    assert note.text == "Primero la bobina.\n\nDespués, la bujía."


@pytest.mark.parametrize("text", ["", " \n ", "a" * 4001])
def test_a_note_empty_or_too_long_is_rejected(text: str) -> None:
    """AC-205."""
    with pytest.raises(ValidationError) as rejected:
        _note(text)

    assert rejected.value.details == {"fields": ["text"]}


def test_a_note_of_4000_characters_is_accepted() -> None:
    assert len(_note("a" * 4000).text) == 4000


def test_changing_a_note_marks_when() -> None:
    """AC-007."""
    changed = _note().changed("Era el inyector del 3", LATER)

    assert changed.text == "Era el inyector del 3"
    assert changed.updated_at == LATER


def test_the_same_text_is_not_a_change() -> None:
    note = _note()

    assert note.changed(f"  {note.text} ", LATER) is note


def test_a_changed_note_is_checked() -> None:
    with pytest.raises(ValidationError):
        _note().changed("  ", LATER)


def test_only_its_author_changes_a_note() -> None:
    """AC-203. Ni el responsable del taller."""
    note = _note()
    note.ensure_changeable_by(AUTHOR)

    for role in Role:
        with pytest.raises(PermissionDeniedError):
            note.ensure_changeable_by(_someone(role))


def test_its_author_and_the_owner_delete_a_note() -> None:
    """AC-008 y AC-203."""
    note = _note()
    note.ensure_deletable_by(AUTHOR)
    note.ensure_deletable_by(_someone(Role.OWNER))
    note.ensure_deletable_by(_someone(Role.ADMIN))

    with pytest.raises(PermissionDeniedError):
        note.ensure_deletable_by(_someone(Role.USER))


def test_the_text_of_a_note_is_not_shown_in_a_log() -> None:
    """DATA-R002: un registro que muestre la nota no lleva su texto."""
    assert "bobina" not in repr(_note())


def test_a_missing_note_says_so() -> None:
    assert TroubleCodeNoteNotFoundError().message == "No se encontró la nota"
