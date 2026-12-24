"""Quien hace cada tipo de trabajo, en el worker (ARCH-R004)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Protocol

from app.contexts.jobs.domain.job import FailureReason, JobKind

StopRequested = Callable[[], bool]


class JobFailedError(Exception):
    """No ha podido. Quien lo hace sabe si repetirlo sirve de algo (JOB-R004)."""

    def __init__(self, reason: FailureReason, *, can_retry: bool) -> None:
        super().__init__(reason)
        self.reason = reason
        self.can_retry = can_retry


class JobStoppedError(Exception):
    """Lo ha dejado porque se pide parar: el intento no cuenta (JOB-R005)."""


class JobPausedError(Exception):
    """Ha hecho una parte y le queda mas: deja pasar a los demas y sigue despues (ING-R003)."""


class JobHandler(Protocol):
    def run(self, document_id: str, stop_requested: StopRequested) -> None:
        """Sin ninguna transaccion abierta. Hacerlo dos veces deja lo mismo que hacerlo una.

        Si tarda, consulta `stop_requested` a menudo: el worker tiene que parar en segundos.
        """


JobHandlers = Mapping[JobKind, JobHandler]
