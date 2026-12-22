"""Repositorios de `identity` con SQLite real (TEST-R004)."""

from __future__ import annotations

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.contexts.identity.domain.account import Account
from app.contexts.identity.domain.login_attempts import LoginAttempts
from app.contexts.identity.domain.session import LIFETIME, Session
from app.contexts.identity.domain.workshop import Workshop
from app.contexts.identity.ports.repositories import ActiveSession, IdentityTransaction
from app.shared.audit import AuditEntry
from app.shared.errors import ConflictError, NotFoundError
from app.shared.ids import new_id
from app.shared.pagination import Page
from app.shared.principal import Role

NOW = datetime(2026, 12, 22, 10, 0, 0, 123456, tzinfo=UTC)
ONE_SECOND = timedelta(seconds=1)


def _workshop(name: str) -> Workshop:
    return Workshop.create(name, NOW)


def _account(workshop: Workshop, username: str = "lola", role: Role = Role.USER) -> Account:
    return Account(
        id=new_id(),
        workshop_id=workshop.id,
        username=username,
        role=role,
        created_at=NOW,
        password_hash="hash-inventado",
    )


@pytest.fixture
def north(identity: IdentityTransaction) -> Workshop:
    workshop = _workshop("Taller Norte")
    with identity() as store:
        store.workshops.add(workshop)
    return workshop


@pytest.fixture
def lola(identity: IdentityTransaction, north: Workshop) -> Account:
    account = _account(north)
    with identity() as store:
        store.accounts.add(account)
        store.sessions.add(Session.opened(account.id, "huella-movil", NOW))
        store.sessions.add(Session.opened(account.id, "huella-portatil", NOW))
    return account


def _open_sessions(identity: IdentityTransaction, now: datetime = NOW) -> list[str]:
    hashes = ("huella-movil", "huella-portatil")
    with identity() as store:
        return [each for each in hashes if store.sessions.find_active(each, now)]


def _at_once[T](times: int, action: Callable[[], T]) -> list[T]:
    barrier = threading.Barrier(times)

    def run(_: int) -> T:
        barrier.wait()
        return action()

    with ThreadPoolExecutor(times) as pool:
        return list(pool.map(run, range(times)))


# --- Talleres


def test_workshop_is_read_as_it_was_saved(identity: IdentityTransaction, north: Workshop) -> None:
    with identity() as store:
        assert store.workshops.get(north.id) == north
        assert store.workshops.get("no-existe") is None


def test_workshop_changes_are_saved(identity: IdentityTransaction, north: Workshop) -> None:
    changed = replace(north, name="Taller Nuevo", is_active=False)

    with identity() as store:
        store.workshops.update(changed)

    with identity() as store:
        assert store.workshops.get(north.id) == changed


def test_unknown_workshop_cannot_be_updated(identity: IdentityTransaction) -> None:
    with pytest.raises(NotFoundError), identity() as store:
        store.workshops.update(_workshop("Taller Fantasma"))


@pytest.mark.usefixtures("north")
def test_repeated_workshop_name_is_a_conflict(identity: IdentityTransaction) -> None:
    south = _workshop("Taller Sur")
    with identity() as store:
        store.workshops.add(south)

    with pytest.raises(ConflictError) as added, identity() as store:
        store.workshops.add(_workshop("Taller Norte"))
    with pytest.raises(ConflictError) as renamed, identity() as store:
        store.workshops.update(replace(south, name="Taller Norte"))

    assert added.value.details == renamed.value.details == {"fields": ["name"]}


def test_workshops_are_listed_by_name_and_in_pages(identity: IdentityTransaction) -> None:
    with identity() as store:
        for name in ("Zona Motor", "taller sur", "Taller Norte", "Autos Luz"):
            store.workshops.add(_workshop(name))

    with identity() as store:
        first = store.workshops.list_page(Page(limit=3))
        second = store.workshops.list_page(Page(limit=3, offset=3))

    assert [each.name for each in first.items] == ["Autos Luz", "Taller Norte", "taller sur"]
    assert [each.name for each in second.items] == ["Zona Motor"]
    assert first.total == second.total == 4


# --- Cuentas


@pytest.mark.parametrize("role", list(Role))
@pytest.mark.parametrize("expires_at", [None, NOW + timedelta(days=7)])
def test_account_is_read_as_it_was_saved(
    identity: IdentityTransaction, north: Workshop, role: Role, expires_at: datetime | None
) -> None:
    account = replace(_account(north, role=role), temporary_password_expires_at=expires_at)

    with identity() as store:
        store.accounts.add(account)

    with identity() as store:
        assert store.accounts.get(north.id, account.id) == account
        assert store.accounts.find_by_username("lola") == account
        assert store.accounts.find_by_username("nadie") is None


def test_account_changes_are_saved(
    identity: IdentityTransaction, north: Workshop, lola: Account
) -> None:
    changed = replace(lola, password_hash="hash-nuevo", is_active=False)

    with identity() as store:
        store.accounts.update(changed)

    with identity() as store:
        assert store.accounts.get(north.id, lola.id) == changed


def test_unknown_account_cannot_be_updated(identity: IdentityTransaction, north: Workshop) -> None:
    with pytest.raises(NotFoundError), identity() as store:
        store.accounts.update(_account(north))


def test_repeated_username_is_a_conflict(
    identity: IdentityTransaction, north: Workshop, lola: Account
) -> None:
    """IDN-R002: una cuenta desactivada conserva su nombre."""
    marta = _account(north, "marta")
    with identity() as store:
        store.accounts.update(replace(lola, is_active=False))
        store.accounts.add(marta)

    with pytest.raises(ConflictError) as added, identity() as store:
        store.accounts.add(_account(north, "lola"))
    with pytest.raises(ConflictError) as renamed, identity() as store:
        store.accounts.update(replace(marta, username="lola"))

    assert added.value.details == renamed.value.details == {"fields": ["username"]}


def test_other_integrity_errors_are_not_announced_as_a_taken_name(
    identity: IdentityTransaction,
) -> None:
    with pytest.raises(IntegrityError, match="FOREIGN KEY"), identity() as store:
        store.accounts.add(_account(_workshop("Taller Fantasma")))


def test_simultaneous_accounts_with_the_same_name_leave_only_one(
    identity: IdentityTransaction, north: Workshop
) -> None:
    """AC-108."""

    def create() -> str:
        try:
            with identity() as store:
                store.accounts.add(_account(north))
        except ConflictError:
            return "conflict"
        return "created"

    assert sorted(_at_once(2, create)) == ["conflict", "created"]
    with identity() as store:
        assert store.accounts.list_page(north.id, Page()).total == 1


def test_accounts_are_listed_by_name_and_in_pages(
    identity: IdentityTransaction, north: Workshop
) -> None:
    """AC-109."""
    names = [f"persona-{number:02}" for number in range(60)]
    with identity() as store:
        for name in reversed(names):
            store.accounts.add(_account(north, name))

    with identity() as store:
        first = store.accounts.list_page(north.id, Page())
        second = store.accounts.list_page(north.id, Page(offset=50))

    assert [each.username for each in (*first.items, *second.items)] == names
    assert (len(first.items), first.total, second.total) == (50, 60, 60)


def test_owners_can_be_listed_and_found_apart(
    identity: IdentityTransaction, north: Workshop
) -> None:
    """AC-209: por esta via el administrador solo llega a los responsables."""
    accounts = {role: _account(north, f"cuenta-{role}", role) for role in Role}
    with identity() as store:
        for account in accounts.values():
            store.accounts.add(account)

    owner = accounts[Role.OWNER]
    with identity() as store:
        listed = store.accounts.list_page(north.id, Page(), Role.OWNER)
        assert (list(listed.items), listed.total) == ([owner], 1)
        assert store.accounts.find_owner(owner.id) == owner
        assert store.accounts.find_owner(accounts[Role.USER].id) is None
        assert store.accounts.find_owner(accounts[Role.ADMIN].id) is None


# --- Sesiones


def test_active_session_brings_its_account_and_its_workshop(
    identity: IdentityTransaction, north: Workshop, lola: Account
) -> None:
    session = Session.opened(lola.id, "huella-movil", NOW)

    with identity() as store:
        assert store.sessions.find_active("huella-movil", NOW) == ActiveSession(
            session, lola, north
        )
        assert store.sessions.find_active("huella-desconocida", NOW) is None


@pytest.mark.usefixtures("lola")
def test_session_expires_unless_it_is_extended(identity: IdentityTransaction) -> None:
    """AC-101."""
    expires_at = NOW + LIFETIME
    with identity() as store:
        store.sessions.extend("huella-movil", expires_at + ONE_SECOND)

    assert _open_sessions(identity, expires_at - ONE_SECOND) == ["huella-movil", "huella-portatil"]
    assert _open_sessions(identity, expires_at) == ["huella-movil"]


def test_session_is_useless_while_its_account_is_deactivated(
    identity: IdentityTransaction, lola: Account
) -> None:
    """AC-106, aunque la sesion siguiera guardada."""
    with identity() as store:
        store.accounts.update(replace(lola, is_active=False))

    assert _open_sessions(identity) == []


@pytest.mark.usefixtures("lola")
def test_session_is_useless_while_its_workshop_is_deactivated(
    identity: IdentityTransaction, north: Workshop
) -> None:
    """AC-107, aunque la sesion siguiera guardada."""
    with identity() as store:
        store.workshops.update(replace(north, is_active=False))

    assert _open_sessions(identity) == []


@pytest.mark.usefixtures("lola")
def test_closing_a_session_leaves_the_others_open(identity: IdentityTransaction) -> None:
    """AC-003."""
    with identity() as store:
        store.sessions.delete("huella-movil")

    assert _open_sessions(identity) == ["huella-portatil"]


@pytest.mark.parametrize(
    ("kept", "expected"), [(None, []), ("huella-portatil", ["huella-portatil"])]
)
def test_sessions_of_an_account_are_closed_except_the_indicated_one(
    identity: IdentityTransaction, lola: Account, kept: str | None, expected: list[str]
) -> None:
    """AC-007 y AC-008."""
    with identity() as store:
        store.sessions.delete_by_account(lola.id, except_hash=kept)

    assert _open_sessions(identity) == expected


@pytest.mark.usefixtures("lola")
def test_expired_sessions_are_cleaned_up(identity: IdentityTransaction) -> None:
    """Se mira con la fecha de antes: si siguiera guardada, aun valdria."""
    expires_at = NOW + LIFETIME
    with identity() as store:
        store.sessions.extend("huella-movil", expires_at + ONE_SECOND)
        store.sessions.delete_expired(expires_at)

    assert _open_sessions(identity) == ["huella-movil"]


# --- Accesos fallidos


def _failures(count: int, at: datetime = NOW, name: str = "huella") -> LoginAttempts:
    return LoginAttempts(username_hash=name, failures=count, last_attempt_at=at)


def test_attempts_are_replaced_and_forgotten(identity: IdentityTransaction) -> None:
    with identity() as store:
        assert store.login_attempts.get("huella") is None
        store.login_attempts.save(_failures(1))
        store.login_attempts.save(_failures(2, NOW + ONE_SECOND))
        store.login_attempts.save(_failures(5, name="otra"))
        assert store.login_attempts.get("huella") == _failures(2, NOW + ONE_SECOND)

        store.login_attempts.delete("huella")
        assert store.login_attempts.get("huella") is None
        assert store.login_attempts.get("otra") == _failures(5, name="otra")


def test_old_attempts_are_cleaned_up(identity: IdentityTransaction) -> None:
    recent = _failures(3, NOW, "reciente")
    with identity() as store:
        store.login_attempts.save(recent)
        store.login_attempts.save(_failures(3, NOW - ONE_SECOND, "antigua"))
        store.login_attempts.delete_older_than(NOW)

        assert store.login_attempts.get("reciente") == recent
        assert store.login_attempts.get("antigua") is None


def test_simultaneous_attempts_are_counted_one_by_one(identity: IdentityTransaction) -> None:
    """AC-110: si leyeran todos los mismos fallos, pasarian los diez."""
    with identity() as store:
        store.login_attempts.save(_failures(4))

    def attempt() -> bool:
        with identity() as store:
            attempts = store.login_attempts.get("huella")
            assert attempts is not None
            if attempts.wait_left(NOW):
                return False
            store.login_attempts.save(attempts.with_attempt(NOW))
            return True

    assert _at_once(10, attempt).count(True) == 1


# --- Transaccion


def test_everything_is_undone_if_something_fails(
    identity: IdentityTransaction, north: Workshop, lola: Account
) -> None:
    """AC-211: la accion, sus consecuencias y su anotacion van juntas."""
    with pytest.raises(RuntimeError), identity() as store:
        store.accounts.update(replace(lola, is_active=False))
        store.sessions.delete_by_account(lola.id)
        store.audit.record(AuditEntry("account.deactivated", lola.id, "otra", north.id, NOW))
        raise RuntimeError("fallo simulado")

    with identity() as store:
        assert store.accounts.get(north.id, lola.id) == lola
    assert _open_sessions(identity) == ["huella-movil", "huella-portatil"]
