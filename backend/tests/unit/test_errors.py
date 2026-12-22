"""Lo que se dice a quien tiene que esperar (SEC-R004)."""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.shared.errors import TooManyAttemptsError


@pytest.mark.parametrize(
    ("wait", "shown", "seconds"),
    [
        (timedelta(milliseconds=1), "1 minuto.", 1),
        (timedelta(seconds=60), "1 minuto.", 60),
        (timedelta(seconds=61), "2 minutos.", 61),
        (timedelta(minutes=15), "15 minutos.", 900),
    ],
)
def test_wait_is_rounded_up(wait: timedelta, shown: str, seconds: int) -> None:
    """Hacia arriba: quien espera lo indicado no vuelve a encontrarse con el aviso."""
    error = TooManyAttemptsError(wait)

    assert error.message == f"Demasiados intentos. Vuelve a probar en {shown}"
    assert error.details == {"retry_after_seconds": seconds}
