"""Los trabajos sobre un documento: traduce lo que dice `documents` a lo que entiende la cola."""

from __future__ import annotations

from collections.abc import Callable

from app.contexts.documents.domain.preparation import PreparationFailedError
from app.contexts.jobs.domain.job import FailureReason
from app.contexts.jobs.ports.handlers import JobFailedError, JobPausedError, JobStoppedError
from app.shared.errors import StorageFullError
from app.shared.programs import ProgramStoppedError, StopRequested

# Falso si le queda trabajo.
Step = Callable[[str, StopRequested], bool]


class DocumentHandler:
    def __init__(self, step: Step, exists: Callable[[str], bool]) -> None:
        self._step = step
        self._exists = exists

    def run(self, document_id: str, stop_requested: StopRequested) -> None:
        try:
            is_finished = self._translated(document_id, stop_requested)
        except JobStoppedError:
            raise
        except Exception:
            if self._exists(document_id):
                raise
            # Lo han eliminado a la mitad, con su fichero: no hay nada que preparar.
            return
        if not is_finished:
            raise JobPausedError

    def _translated(self, document_id: str, stop_requested: StopRequested) -> bool:
        try:
            return self._step(document_id, stop_requested)
        except ProgramStoppedError:
            raise JobStoppedError from None
        except StorageFullError:
            raise JobFailedError(FailureReason.STORAGE_FULL, can_retry=True) from None
        except PreparationFailedError as error:
            reason = FailureReason(error.obstacle)
            raise JobFailedError(reason, can_retry=error.can_retry) from None
