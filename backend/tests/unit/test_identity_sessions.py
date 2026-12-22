"""Sesion que se prolonga con el uso (IDN-R014)."""

from __future__ import annotations

from base64 import urlsafe_b64decode
from datetime import UTC, datetime, timedelta

from app.contexts.identity.domain.session import Session, new_token

NOW = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
ONE_DAY = timedelta(days=1)
ONE_SECOND = timedelta(seconds=1)


def _session() -> Session:
    return Session.opened("cuenta", "huella-inventada", NOW)


def test_session_expires_after_thirty_days_without_use() -> None:
    """AC-101."""
    session = _session()

    assert not session.is_expired(NOW + 30 * ONE_DAY - ONE_SECOND)
    assert session.is_expired(NOW + 30 * ONE_DAY)


def test_session_used_every_twenty_days_stays_open() -> None:
    """AC-101."""
    session = _session()

    for days in range(20, 101, 20):
        now = NOW + days * ONE_DAY
        assert not session.is_expired(now)
        assert session.should_be_extended(now)
        session = session.extended(now)

    assert session.created_at == NOW
    assert session.is_expired(NOW + 130 * ONE_DAY)


def test_session_is_extended_once_a_day_at_most() -> None:
    """Para no escribir en la base de datos en cada peticion."""
    session = _session()

    assert not session.should_be_extended(NOW + ONE_DAY - ONE_SECOND)
    assert session.should_be_extended(NOW + ONE_DAY)

    extended = session.extended(NOW + ONE_DAY)
    assert not extended.should_be_extended(NOW + 2 * ONE_DAY - ONE_SECOND)
    assert extended.should_be_extended(NOW + 2 * ONE_DAY)


def test_session_fingerprint_is_hidden_when_printed() -> None:
    assert "huella-inventada" not in repr(_session())


def test_session_token_has_the_agreed_length_and_never_repeats() -> None:
    """32 bytes aleatorios: no se puede adivinar."""
    tokens = [new_token() for _ in range(100)]

    assert len(set(tokens)) == len(tokens)
    assert all(len(urlsafe_b64decode(token + "=")) == 32 for token in tokens)
