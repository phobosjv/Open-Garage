"""Espera creciente tras varios accesos fallidos (SEC-R004, IDN-R010)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.contexts.identity.domain.login_attempts import LoginAttempts

NOW = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
ONE_DAY = timedelta(hours=24)
ONE_SECOND = timedelta(seconds=1)
NO_WAIT = timedelta(0)


def _after(failures: int) -> tuple[LoginAttempts, datetime]:
    """Falla tantas veces seguidas, respetando siempre la espera."""
    now = NOW
    attempts = LoginAttempts.none_yet("huella", now)
    for _ in range(failures):
        now += attempts.wait_left(now)
        attempts = attempts.with_attempt(now)
    return attempts, now


@pytest.mark.parametrize(
    ("failures", "minutes"),
    [(0, 0), (1, 0), (4, 0), (5, 1), (6, 2), (7, 4), (8, 8), (9, 15), (10, 15), (50, 15)],
)
def test_wait_grows_with_each_failure_up_to_a_limit(failures: int, minutes: int) -> None:
    """AC-103."""
    attempts, now = _after(failures)

    assert attempts.failures == failures
    assert attempts.wait_left(now) == timedelta(minutes=minutes)


def test_wait_runs_out_with_time() -> None:
    """AC-103."""
    attempts, now = _after(5)

    assert attempts.wait_left(now + timedelta(seconds=59)) == ONE_SECOND
    assert attempts.wait_left(now + timedelta(seconds=60)) == NO_WAIT
    assert attempts.wait_left(now + ONE_DAY) == NO_WAIT


def test_attempt_during_the_wait_does_not_extend_it() -> None:
    attempts, now = _after(5)

    again = attempts.with_attempt(now + timedelta(seconds=30))

    assert again == attempts
    assert again.wait_left(now + timedelta(seconds=60)) == NO_WAIT


def test_simultaneous_attempts_only_let_one_through() -> None:
    """AC-110: el intento se anota antes de comprobar la contrasena."""
    attempts, now = _after(4)

    allowed = 0
    for _ in range(10):
        if not attempts.wait_left(now):
            allowed += 1
        attempts = attempts.with_attempt(now)

    assert allowed == 1


@pytest.mark.parametrize(
    ("elapsed", "failures"),
    [(ONE_DAY - ONE_SECOND, 10), (ONE_DAY, 1), (30 * ONE_DAY, 1)],
)
def test_failures_are_forgotten_after_a_day(elapsed: timedelta, failures: int) -> None:
    attempts, now = _after(9)

    assert attempts.with_attempt(now + elapsed).failures == failures
