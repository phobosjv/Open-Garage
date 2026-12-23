"""Lo que el `admin` ve y puede hacer con la cola (JOB-R007)."""

from __future__ import annotations

from app.contexts.jobs.domain.job import QueueSummary
from app.contexts.jobs.ports.repositories import JobsTransaction
from app.shared.audit import AuditEntry
from app.shared.clock import Clock
from app.shared.principal import Principal, Role


class Queue:
    def __init__(self, write: JobsTransaction, read: JobsTransaction, clock: Clock) -> None:
        self._write = write
        self._read = read
        self._clock = clock

    def summary(self, actor: Principal) -> QueueSummary:
        actor.require_role(Role.ADMIN)
        with self._read() as store:
            return store.jobs.summary()

    def retry_failed(self, actor: Principal) -> QueueSummary:
        """Todos a la vez: elegir uno obligaria a decir de que documento es."""
        actor.require_role(Role.ADMIN)
        now = self._clock()
        with self._write() as store:
            if store.jobs.retry_failed(now):
                store.audit.record(
                    AuditEntry("jobs.retried", "failed", actor.account_id, None, now)
                )
            return store.jobs.summary()
