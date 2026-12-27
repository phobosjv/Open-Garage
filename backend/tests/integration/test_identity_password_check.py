"""Repetir la contrasena para algo delicado, como restaurar una copia (OPS-R008, SEC-R004)."""

from __future__ import annotations

import pytest
from identity_support import PASSWORD, WRONG_PASSWORD
from structlog.testing import capture_logs

from app.contexts.identity.application.access import Access
from app.contexts.identity.domain.account import Account
from app.shared.errors import TooManyAttemptsError, UnauthenticatedError
from app.shared.principal import Principal, Role


def _as(account: Account) -> Principal:
    return Principal(account.id, account.workshop_id, Role.OWNER)


def test_says_if_the_password_is_the_one_of_who_asks(access: Access, paco: Account) -> None:
    with capture_logs() as logs:
        assert access.confirm_password(_as(paco), PASSWORD)
        assert not access.confirm_password(_as(paco), WRONG_PASSWORD)

    assert logs == [{"event": "login_failed", "log_level": "warning", "account_id": paco.id}]


def test_a_password_from_any_keyboard(access: Access, paco: Account) -> None:
    """Una eñe puede llegar codificada en una pieza o en dos, como al entrar."""
    one_piece, two_pieces = "contrase\u00f1a larga", "contrasen\u0303a larga"
    opened = access.log_in("paco", PASSWORD)
    access.change_password(opened.active, PASSWORD, two_pieces)

    assert access.confirm_password(_as(paco), one_piece)


def test_wrong_passwords_count_as_failed_logins(access: Access, paco: Account) -> None:
    """Una sesion de `admin` abierta no sirve para probar contrasenas sin limite."""
    for _ in range(5):
        assert not access.confirm_password(_as(paco), WRONG_PASSWORD)

    with pytest.raises(TooManyAttemptsError):
        access.confirm_password(_as(paco), PASSWORD)
    with pytest.raises(TooManyAttemptsError):
        access.log_in("paco", PASSWORD)


def test_the_right_password_forgets_the_failures(access: Access, paco: Account) -> None:
    """Como al entrar: los fallos de antes no se suman a los de despues."""
    for _ in range(4):
        assert not access.confirm_password(_as(paco), WRONG_PASSWORD)
    assert access.confirm_password(_as(paco), PASSWORD)

    for _ in range(4):
        assert not access.confirm_password(_as(paco), WRONG_PASSWORD)
    assert access.confirm_password(_as(paco), PASSWORD)


def test_an_account_that_is_no_longer_there(access: Access, paco: Account) -> None:
    gone = Principal("no-existe", paco.workshop_id, Role.ADMIN)

    with pytest.raises(UnauthenticatedError):
        access.confirm_password(gone, PASSWORD)
