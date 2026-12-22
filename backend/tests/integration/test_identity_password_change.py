"""Cambiar la propia contrasena, tambien la temporal."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta

import pytest
from identity_support import NEW_PASSWORD, NOW, PASSWORD, WRONG_PASSWORD, SpyHasher
from structlog.testing import capture_logs

from app.contexts.identity.application.access import Access
from app.contexts.identity.domain.account import Account
from app.contexts.identity.ports.repositories import IdentityStore, IdentityTransaction
from app.shared.errors import (
    InvalidCredentialsError,
    TooManyAttemptsError,
    UnauthenticatedError,
    ValidationError,
)


def _reset(store: IdentityStore, account: Account) -> Account:
    store.sessions.delete_by_account(account.id)
    return replace(account, password_hash="hash-restablecido")


def _deactivated(store: IdentityStore, account: Account) -> Account:
    return replace(account, is_active=False)


def _logged_out(store: IdentityStore, account: Account) -> Account:
    store.sessions.delete_by_account(account.id)
    return account


def test_own_password_replaces_the_temporary_one(
    access: Access, identity: IdentityTransaction, paco: Account
) -> None:
    """AC-005."""
    with identity() as store:
        store.accounts.update(replace(paco, temporary_password_expires_at=NOW + timedelta(days=7)))
    opened = access.log_in("paco", PASSWORD)
    assert opened.active.account.must_change_password

    renewed = access.change_password(opened.active, PASSWORD, NEW_PASSWORD)

    assert not renewed.active.account.must_change_password
    assert access.identify(renewed.token).active == renewed.active


@pytest.mark.usefixtures("paco")
def test_only_the_browser_that_changes_the_password_stays_open(access: Access) -> None:
    """AC-007: y con otro identificador, por si alguien conocia el anterior."""
    phone, laptop = (access.log_in("paco", PASSWORD) for _ in range(2))

    renewed = access.change_password(phone.active, PASSWORD, NEW_PASSWORD)

    for closed in (phone, laptop):
        with pytest.raises(UnauthenticatedError):
            access.identify(closed.token)
    assert access.identify(renewed.token).active == renewed.active
    with pytest.raises(InvalidCredentialsError):
        access.log_in("paco", PASSWORD)
    assert access.log_in("paco", NEW_PASSWORD).active.account == renewed.active.account


@pytest.mark.usefixtures("paco")
def test_new_password_is_the_same_from_any_keyboard(access: Access) -> None:
    """Una eñe puede llegar codificada en una pieza o en dos."""
    one_piece, two_pieces = "contrase\u00f1a larga", "contrasen\u0303a larga"
    opened = access.log_in("paco", PASSWORD)

    renewed = access.change_password(opened.active, PASSWORD, two_pieces)

    access.log_in("paco", one_piece)
    access.change_password(renewed.active, two_pieces, NEW_PASSWORD)


@pytest.mark.usefixtures("paco")
def test_wrong_current_password_changes_nothing(access: Access) -> None:
    opened = access.log_in("paco", PASSWORD)

    with pytest.raises(ValidationError) as rejected:
        access.change_password(opened.active, WRONG_PASSWORD, NEW_PASSWORD)

    assert rejected.value.details == {"fields": ["current_password"]}
    assert access.identify(opened.token).active == opened.active
    access.log_in("paco", PASSWORD)


@pytest.mark.usefixtures("paco")
def test_wrong_current_passwords_count_as_failed_logins(access: Access) -> None:
    """Una sesion ajena abierta no sirve para probar contrasenas sin limite."""
    opened = access.log_in("paco", PASSWORD)
    with capture_logs() as logs:
        for _ in range(5):
            with pytest.raises(ValidationError):
                access.change_password(opened.active, WRONG_PASSWORD, NEW_PASSWORD)

        with pytest.raises(TooManyAttemptsError):
            access.change_password(opened.active, PASSWORD, NEW_PASSWORD)
        with pytest.raises(TooManyAttemptsError):
            access.log_in("paco", PASSWORD)

    assert [entry["event"] for entry in logs] == ["login_failed"] * 5 + ["login_throttled"] * 2


@pytest.mark.usefixtures("paco")
@pytest.mark.parametrize("new", ["once letras", PASSWORD])
def test_invalid_new_password_does_not_count_as_a_failed_login(access: Access, new: str) -> None:
    """AC-207."""
    opened = access.log_in("paco", PASSWORD)

    for _ in range(5):
        with pytest.raises(ValidationError) as rejected:
            access.change_password(opened.active, PASSWORD, new)
        assert rejected.value.details == {"fields": ["password"]}
        assert new not in rejected.value.message

    access.change_password(opened.active, PASSWORD, NEW_PASSWORD)


@pytest.mark.parametrize("change", [_reset, _deactivated, _logged_out])
def test_password_is_not_changed_if_the_session_is_closed_meanwhile(
    access: Access,
    identity: IdentityTransaction,
    hasher: SpyHasher,
    paco: Account,
    change: Callable[[IdentityStore, Account], Account],
) -> None:
    """La cuenta queda como la haya dejado quien cerro la sesion."""
    opened = access.log_in("paco", PASSWORD)
    left_by_others: list[Account] = []

    def meanwhile() -> None:
        with identity() as store:
            changed = change(store, paco)
            store.accounts.update(changed)
            left_by_others.append(changed)

    hasher.meanwhile = meanwhile
    with pytest.raises(UnauthenticatedError):
        access.change_password(opened.active, PASSWORD, NEW_PASSWORD)

    with identity() as store:
        assert store.accounts.get(paco.workshop_id, paco.id) == left_by_others[-1]
