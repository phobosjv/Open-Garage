"""Espera creciente tras varios accesos fallidos (SEC-R004, IDN-R010).

Se cuenta por nombre de usuario, exista o no. La API ve todas las peticiones con la
direccion de nginx: un limite por IP haria que los fallos de uno bloquearan a todos.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta

FAILURES_BEFORE_WAITING = 5
WAITS = tuple(timedelta(minutes=minutes) for minutes in (1, 2, 4, 8, 15))
FORGET_AFTER = timedelta(hours=24)

_NO_WAIT = timedelta(0)


@dataclass(frozen=True, kw_only=True)
class LoginAttempts:
    """Fallos seguidos con un mismo nombre."""

    username_hash: str
    failures: int
    last_attempt_at: datetime

    @classmethod
    def none_yet(cls, username_hash: str, now: datetime) -> LoginAttempts:
        return cls(username_hash=username_hash, failures=0, last_attempt_at=now)

    def wait_left(self, now: datetime) -> timedelta:
        if self.failures < FAILURES_BEFORE_WAITING:
            return _NO_WAIT
        step = min(self.failures - FAILURES_BEFORE_WAITING, len(WAITS) - 1)
        return max(_NO_WAIT, self.last_attempt_at + WAITS[step] - now)

    def with_attempt(self, now: datetime) -> LoginAttempts:
        """Se anota antes de comprobar la contrasena, y se borra todo si acierta.

        Un intento durante la espera no cuenta. Si contara, bastaria con insistir para
        dejar a otra persona sin entrar.
        """
        if self.wait_left(now):
            return self
        remembered = self.failures if now - self.last_attempt_at < FORGET_AFTER else 0
        return replace(self, failures=remembered + 1, last_attempt_at=now)
