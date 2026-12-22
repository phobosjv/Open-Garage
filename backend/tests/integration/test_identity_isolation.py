"""Aislamiento entre dos talleres (TEST-R010, ADR-0012)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import NamedTuple

import pytest

from app.contexts.identity.domain.account import Account
from app.contexts.identity.domain.session import Session
from app.contexts.identity.domain.workshop import Workshop
from app.contexts.identity.ports.repositories import IdentityTransaction
from app.shared.errors import ConflictError, NotFoundError
from app.shared.pagination import Page
from app.shared.principal import Role

NOW = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)


class Neighbours(NamedTuple):
    """Dos talleres con una cuenta y una sesion cada uno."""

    paco: Account
    marta: Account


@pytest.fixture
def neighbours(identity: IdentityTransaction) -> Neighbours:
    accounts = []
    with identity() as store:
        for name, username in (("Taller Norte", "paco"), ("Taller Sur", "marta")):
            workshop = Workshop.create(name, NOW)
            account = Account.first_owner(workshop.id, username, "hash-inventado", NOW)
            store.workshops.add(workshop)
            store.accounts.add(account)
            store.sessions.add(Session.opened(account.id, f"huella-{username}", NOW))
            accounts.append(account)
    return Neighbours(*accounts)


def _open_sessions(identity: IdentityTransaction) -> list[str]:
    with identity() as store:
        return [
            each
            for each in ("huella-paco", "huella-marta")
            if store.sessions.find_active(each, NOW)
        ]


def test_account_of_another_workshop_is_not_found(
    identity: IdentityTransaction, neighbours: Neighbours
) -> None:
    """AC-204."""
    paco, marta = neighbours

    with identity() as store:
        assert store.accounts.get(paco.workshop_id, paco.id) == paco
        assert store.accounts.get(paco.workshop_id, marta.id) is None


@pytest.mark.parametrize("role", [None, Role.OWNER])
def test_list_only_shows_the_own_workshop(
    identity: IdentityTransaction, neighbours: Neighbours, role: Role | None
) -> None:
    """AC-006: tampoco el total revela cuantas cuentas hay en otros."""
    with identity() as store:
        for account in neighbours:
            listed = store.accounts.list_page(account.workshop_id, Page(), role)
            assert (list(listed.items), listed.total) == ([account], 1)


def test_account_of_another_workshop_cannot_be_changed(
    identity: IdentityTransaction, neighbours: Neighbours
) -> None:
    """IDN-R001: tampoco vale para llevarse la cuenta al taller propio."""
    paco, marta = neighbours
    stolen = replace(marta, workshop_id=paco.workshop_id, password_hash="hash-ajeno")

    with pytest.raises(NotFoundError), identity() as store:
        store.accounts.update(stolen)

    with identity() as store:
        assert store.accounts.get(marta.workshop_id, marta.id) == marta


def test_username_taken_in_another_workshop_does_not_say_where(
    identity: IdentityTransaction, neighbours: Neighbours
) -> None:
    """AC-206: mismo aviso, este en el propio taller o en otro, activa o no."""
    paco, marta = neighbours
    refusals = []

    for taken in (paco, marta, replace(marta, is_active=False)):
        with identity() as store:
            store.accounts.update(taken)
        with pytest.raises(ConflictError) as refused, identity() as store:
            store.accounts.add(
                Account.first_owner(paco.workshop_id, taken.username, "hash-inventado", NOW)
            )
        refusals.append((refused.value.message, refused.value.details))

    assert refusals == [refusals[0]] * 3


def test_closing_the_sessions_of_a_workshop_leaves_the_other_open(
    identity: IdentityTransaction, neighbours: Neighbours
) -> None:
    """AC-107."""
    with identity() as store:
        store.sessions.delete_by_workshop(neighbours.paco.workshop_id)

    assert _open_sessions(identity) == ["huella-marta"]


def test_closing_the_sessions_of_an_account_leaves_the_other_open(
    identity: IdentityTransaction, neighbours: Neighbours
) -> None:
    with identity() as store:
        store.sessions.delete_by_account(neighbours.paco.id)

    assert _open_sessions(identity) == ["huella-marta"]
