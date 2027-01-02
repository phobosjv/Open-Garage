"""Repositorio de notas sobre codigos de averia, con SQLite real (TEST-R004, OBD-R006, OBD-R007)."""

from __future__ import annotations

from datetime import timedelta

import pytest
from obd_support import NOW, a_code, a_note, add_codes, add_notes, notes_of

from app.container import Container
from app.contexts.identity.domain.account import Account
from app.contexts.obd.domain.note import TroubleCodeNoteNotFoundError
from app.contexts.obd.domain.values import CodeKey
from app.contexts.obd.ports.repositories import ObdTransaction

SEAT = CodeKey.of("P1234", "Seat")
LATER = NOW + timedelta(hours=1)


@pytest.fixture
def obd(container: Container) -> ObdTransaction:
    return container.obd_transaction


def test_notes_come_from_the_oldest_and_only_of_that_code_and_brand(
    obd: ObdTransaction, paco: Account
) -> None:
    """AC-007. El mismo codigo de otra marca, o generico, es otro codigo (OBD-R002)."""
    workshop, author = paco.workshop_id, paco.id
    newer = a_note(workshop, author, SEAT, "La segunda", LATER)
    older = a_note(workshop, author, SEAT, "Primera línea\nSegunda línea", NOW)
    add_notes(
        obd,
        newer,
        older,
        a_note(workshop, author, CodeKey.of("P1234", "Ford")),
        a_note(workshop, author, CodeKey.of("P1234", None)),
        a_note(workshop, author, CodeKey.of("P1235", "Seat")),
    )

    assert notes_of(obd, workshop, CodeKey.of("P1234", "SEAT")) == [older, newer]


def test_a_changed_note_is_saved(obd: ObdTransaction, paco: Account) -> None:
    """AC-007."""
    note = a_note(paco.workshop_id, paco.id, SEAT)
    add_notes(obd, note)
    changed = note.changed("Era el inyector", LATER)

    with obd() as store:
        store.notes.update(changed)

    with obd() as store:
        assert store.notes.get(paco.workshop_id, note.id) == changed


def test_a_deleted_note_is_gone(obd: ObdTransaction, paco: Account) -> None:
    """AC-008."""
    note = a_note(paco.workshop_id, paco.id, SEAT)
    add_notes(obd, note)

    with obd() as store:
        store.notes.delete(paco.workshop_id, note.id)

    assert notes_of(obd, paco.workshop_id, SEAT) == []


def test_notes_outlive_their_code(obd: ObdTransaction, paco: Account) -> None:
    """AC-105 (OBD-R006): se borra el codigo, se crea otra vez, y la nota vuelve."""
    code = a_code("P1234", "Seat")
    note = a_note(paco.workshop_id, paco.id, code.key)
    add_codes(obd, code)
    add_notes(obd, note)

    with obd() as store:
        store.codes.delete(code.id)
    assert notes_of(obd, paco.workshop_id, SEAT) == [note]
    add_codes(obd, a_code("P1234", "SEAT"))

    assert notes_of(obd, paco.workshop_id, SEAT) == [note]


def test_a_missing_note_cannot_be_changed_or_deleted(obd: ObdTransaction, paco: Account) -> None:
    note = a_note(paco.workshop_id, paco.id, SEAT)

    with obd() as store, pytest.raises(TroubleCodeNoteNotFoundError):
        store.notes.update(note)
    with obd() as store, pytest.raises(TroubleCodeNoteNotFoundError):
        store.notes.delete(paco.workshop_id, note.id)
    with obd() as store:
        assert store.notes.get(paco.workshop_id, note.id) is None
