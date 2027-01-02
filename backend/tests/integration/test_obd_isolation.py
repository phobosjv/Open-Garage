"""Aislamiento de las notas sobre los codigos de averia entre dos talleres (TEST-R010, ADR-0012)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

import pytest
import sqlalchemy as sa
from obd_support import NOW, a_note, add_notes, notes_of

from app.container import Container
from app.contexts.identity.domain.account import Account
from app.contexts.identity.domain.workshop import Workshop
from app.contexts.identity.ports.repositories import IdentityTransaction
from app.contexts.obd.domain.note import TroubleCodeNote
from app.contexts.obd.domain.values import CodeKey
from app.contexts.obd.ports.repositories import ObdTransaction
from app.shared.errors import NotFoundError

Saved = Callable[[], dict[str, list[sa.Row]]]
KEY = CodeKey.of("P0300", None)


@pytest.fixture
def obd(container: Container) -> ObdTransaction:
    return container.obd_transaction


@pytest.fixture
def neighbours(
    obd: ObdTransaction,
    identity: IdentityTransaction,
    paco: Account,
    add_account: Callable[..., Account],
) -> dict[str, TroubleCodeNote]:
    """Dos talleres, cada uno con una nota sobre el mismo codigo."""
    other = Workshop.create("Taller Norte", NOW)
    with identity() as store:
        store.workshops.add(other)
    lola = add_account(other.id, "lola")
    notes = {
        "Sur": a_note(paco.workshop_id, paco.id, KEY, "Nota del sur"),
        "Norte": a_note(other.id, lola.id, KEY, "Nota del norte"),
    }
    add_notes(obd, *notes.values())
    return notes


def test_each_workshop_only_reads_its_own(
    obd: ObdTransaction, neighbours: dict[str, TroubleCodeNote]
) -> None:
    """AC-202 y AC-204: tampoco el `admin` ve las de otro taller desde la aplicacion."""
    south, north = neighbours["Sur"], neighbours["Norte"]

    assert notes_of(obd, south.workshop_id, KEY) == [south]
    assert notes_of(obd, north.workshop_id, KEY) == [north]
    with obd() as store:
        assert store.notes.get(south.workshop_id, north.id) is None
        assert store.notes.get(north.workshop_id, south.id) is None


def test_no_workshop_changes_or_deletes_another_ones(
    obd: ObdTransaction, neighbours: dict[str, TroubleCodeNote], saved: Saved
) -> None:
    """AC-202: responde como si no existiera, y nada cambia.

    La nota del otro taller, con el taller de la sesion: el repositorio lo toma de ella.
    """
    south, north = neighbours["Sur"], neighbours["Norte"]
    before = saved()

    for own, foreign in ((south, north), (north, south)):
        taken = replace(foreign, workshop_id=own.workshop_id, text="Cambiada")
        with obd() as store, pytest.raises(NotFoundError):
            store.notes.update(taken)
        with obd() as store, pytest.raises(NotFoundError):
            store.notes.delete(own.workshop_id, foreign.id)

    assert saved() == before
