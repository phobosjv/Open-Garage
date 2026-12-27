"""Cerrar todas las sesiones de la instalacion, como tras restaurar una copia (OPS-R009)."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from identity_support import PASSWORD

from app.contexts.identity.application.access import Access
from app.contexts.identity.domain.account import Account
from app.shared.errors import UnauthenticatedError


def test_every_session_of_every_account_is_closed(
    access: Access, paco: Account, add_account: Callable[..., Account]
) -> None:
    """Tambien las de otros talleres y la de quien lo pide: todas volverian a valer."""
    add_account(paco.workshop_id, "lola")
    opened = [access.log_in(name, PASSWORD) for name in ("paco", "paco", "lola")]

    access.close_all_sessions()

    for each in opened:
        with pytest.raises(UnauthenticatedError):
            access.identify(each.token)
    access.log_in("paco", PASSWORD)


def test_with_no_session_open_nothing_happens(access: Access) -> None:
    access.close_all_sessions()
