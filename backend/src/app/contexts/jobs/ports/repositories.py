"""Lo que `jobs` necesita guardar y como lo pide (ARCH-R003)."""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from contextlib import AbstractContextManager
from datetime import datetime
from typing import Protocol

from app.contexts.jobs.domain.job import Job, JobKind, JobPriority, QueueSummary
from app.shared.audit import AuditLog


class JobRepository(Protocol):
    """La cola. Es de la instalacion: no sabe de talleres."""

    def enqueue(
        self, kind: JobKind, document_id: str, priority: JobPriority, now: datetime
    ) -> None:
        """Si ya tenia uno de ese tipo, vuelve a empezar. Si esta en curso, no hace nada."""

    def take_next(self, kinds: Collection[JobKind], now: datetime) -> Job | None:
        """Lo marca en curso y cuenta el intento. None si no hay o si ya hay otro en curso."""

    def find_running(self) -> Job | None: ...

    def save(self, job: Job) -> None:
        """No falla si ya no existe: su documento se ha eliminado mientras tanto."""

    def retry_failed(self, now: datetime) -> int:
        """Todos los fallidos vuelven a empezar. Devuelve cuantos eran."""

    def retry_failed_of(self, document_id: str, now: datetime) -> None:
        """Lo mismo, solo con los de un documento."""

    def list_of(self, document_ids: Collection[str]) -> Sequence[Job]: ...

    def summary(self) -> QueueSummary: ...


class JobsStore(Protocol):
    """Todo dentro de una misma transaccion (DATA-R009)."""

    jobs: JobRepository
    audit: AuditLog


JobsTransaction = Callable[[], AbstractContextManager[JobsStore]]
