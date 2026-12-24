"""Un trabajo de la cola, y que pasa cuando sale bien, falla o se corta (JOB-R002 a JOB-R006)."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import IntEnum, StrEnum

# Lo que se espera tras cada fallo. Despues del ultimo intento ya no se espera.
_WAITS = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=25))
MAX_ATTEMPTS = len(_WAITS) + 1


class JobKind(StrEnum):
    PREPARE_DOCUMENT = "document.prepare"
    READ_SCANNED_PAGES = "document.ocr"


class JobState(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class JobPriority(IntEnum):
    """Primero el numero mas bajo."""

    NEW = 0
    BULK = 1  # lo que se rehace en bloque y lo que ya estaba
    SLOW = 2  # el OCR: un manual puede tardar media hora (ING-R003)


class FailureReason(StrEnum):
    """Lista cerrada: el texto de un error puede llevar datos del documento (JOB-R006)."""

    UNEXPECTED_ERROR = "unexpected_error"
    INTERRUPTED = "interrupted"
    DAMAGED = "damaged"
    PROTECTED = "protected"
    TOO_COMPLEX = "too_complex"
    STORAGE_FULL = "storage_full"


@dataclass(frozen=True, kw_only=True)
class Job:
    """Al tomarlo ya se cuenta el intento: asi tambien cuentan los que corta un apagon."""

    id: str
    document_id: str
    kind: JobKind
    state: JobState
    priority: JobPriority
    attempts: int
    reason: FailureReason | None
    due_at: datetime
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None

    def done(self, now: datetime) -> Job:
        return replace(self, state=JobState.DONE, reason=None, finished_at=now)

    def failed(self, reason: FailureReason, now: datetime, *, can_retry: bool) -> Job:
        """Si queda pendiente, es que se volvera a intentar (JOB-R004)."""
        ended = replace(self, reason=reason, finished_at=now)
        if not can_retry or self.attempts >= MAX_ATTEMPTS:
            return replace(ended, state=JobState.FAILED)
        due_at = now + _WAITS[self.attempts - 1]
        return replace(ended, state=JobState.PENDING, due_at=due_at)

    def interrupted(self, now: datetime) -> Job:
        """Cuenta como un fallo: si es el documento quien tumba el worker, no sera eterno."""
        return self.failed(FailureReason.INTERRUPTED, now, can_retry=True)

    def stopped(self, now: datetime) -> Job:
        """El worker se para de forma ordenada: el intento no cuenta (JOB-R005)."""
        return replace(self, state=JobState.PENDING, attempts=self.attempts - 1, finished_at=now)

    def paused(self, now: datetime) -> Job:
        """Ha hecho una parte y le queda mas. Conserva su turno, y el intento no cuenta."""
        return replace(self.stopped(now), reason=None)


class ProgressState(StrEnum):
    PENDING = "pending"
    READY = "ready"
    FAILED = "failed"


@dataclass(frozen=True)
class Progress:
    """Como va un documento, con todos sus trabajos a la vez."""

    state: ProgressState
    reason: FailureReason | None = None

    @classmethod
    def of(cls, jobs: Collection[Job]) -> Progress:
        waiting = [job for job in jobs if job.state in (JobState.PENDING, JobState.RUNNING)]
        failed = [job for job in jobs if job.state is JobState.FAILED]
        if waiting:
            reasons = (job.reason for job in waiting if job.reason is not None)
            return cls(ProgressState.PENDING, next(reasons, None))
        if failed:
            return cls(ProgressState.FAILED, failed[0].reason)
        return cls(ProgressState.READY)


@dataclass(frozen=True)
class FailureCount:
    reason: FailureReason
    count: int


@dataclass(frozen=True, kw_only=True)
class QueueSummary:
    """Ni documentos ni talleres: solo cuantos (JOB-R007)."""

    pending: int
    running: int
    done: int
    failed: int
    failures: Sequence[FailureCount]
