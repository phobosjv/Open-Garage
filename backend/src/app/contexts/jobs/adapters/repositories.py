"""La cola sobre SQLite."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Collection, Sequence
from contextlib import AbstractContextManager
from dataclasses import asdict
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session as DbSession

from app.contexts.jobs.adapters.tables import JobRow
from app.contexts.jobs.domain.job import (
    FailureCount,
    FailureReason,
    Job,
    JobKind,
    JobPriority,
    JobState,
    QueueSummary,
)
from app.contexts.jobs.ports.repositories import JobRepository, JobsTransaction
from app.platform.audit import SqlAuditLog
from app.platform.db import store_transaction
from app.shared.audit import AuditLog
from app.shared.ids import new_id


def _from_the_start(now: datetime) -> dict[str, object]:
    return {
        "state": JobState.PENDING,
        "attempts": 0,
        "reason": None,
        "due_at": now,
        "started_at": None,
        "finished_at": None,
    }


def _to_job(row: JobRow) -> Job:
    return Job(
        id=row.id,
        document_id=row.document_id,
        kind=JobKind(row.kind),
        state=JobState(row.state),
        priority=JobPriority(row.priority),
        attempts=row.attempts,
        reason=None if row.reason is None else FailureReason(row.reason),
        due_at=row.due_at,
        created_at=row.created_at,
        started_at=row.started_at,
        finished_at=row.finished_at,
    )


class SqlJobRepository:
    def __init__(self, db: DbSession) -> None:
        self._db = db

    def enqueue(
        self, kind: JobKind, document_id: str, priority: JobPriority, now: datetime
    ) -> None:
        again = {"priority": priority, **_from_the_start(now)}
        job = sqlite_insert(JobRow).values(
            id=new_id(), document_id=document_id, kind=kind, created_at=now, **again
        )
        self._db.execute(
            job.on_conflict_do_update(
                index_elements=["document_id", "kind"],
                set_=again,
                where=JobRow.state != JobState.RUNNING,
            )
        )

    def take_next(self, kinds: Collection[JobKind], now: datetime) -> Job | None:
        waiting = sa.select(JobRow.id).where(
            JobRow.state == JobState.PENDING, JobRow.due_at <= now, JobRow.kind.in_(kinds)
        )
        following = waiting.order_by(JobRow.priority, JobRow.due_at).limit(1)
        other = sa.select(JobRow.id).where(JobRow.state == JobState.RUNNING)
        # Una sola instruccion: nadie puede tomarlo entre que se elige y se marca.
        take = sa.update(JobRow).where(
            JobRow.id == following.scalar_subquery(), other.scalar_subquery().is_(None)
        )
        taken = take.values(
            state=JobState.RUNNING,
            attempts=JobRow.attempts + 1,
            started_at=now,
            finished_at=None,
        )
        row = self._db.scalar(taken.returning(JobRow))
        return None if row is None else _to_job(row)

    def find_running(self) -> Job | None:
        row = self._db.scalar(sa.select(JobRow).where(JobRow.state == JobState.RUNNING))
        return None if row is None else _to_job(row)

    def save(self, job: Job) -> None:
        self._db.execute(sa.update(JobRow).where(JobRow.id == job.id).values(**asdict(job)))

    def retry_failed(self, now: datetime) -> int:
        failed = sa.update(JobRow).where(JobRow.state == JobState.FAILED)
        retried = failed.values(**_from_the_start(now)).returning(JobRow.id)
        return len(self._db.scalars(retried).all())

    def retry_failed_of(self, document_id: str, now: datetime) -> None:
        failed = sa.and_(JobRow.document_id == document_id, JobRow.state == JobState.FAILED)
        self._db.execute(sa.update(JobRow).where(failed).values(**_from_the_start(now)))

    def list_of(self, document_ids: Collection[str]) -> Sequence[Job]:
        rows = self._db.scalars(sa.select(JobRow).where(JobRow.document_id.in_(document_ids)))
        return [_to_job(row) for row in rows]

    def summary(self) -> QueueSummary:
        row = JobRow
        groups = sa.select(row.state, row.reason, sa.func.count()).group_by(row.state, row.reason)
        count_of: Counter[str] = Counter()
        failures = []
        for state, reason, count in self._db.execute(groups):
            count_of[state] += count
            # Uno pendiente tambien guarda el motivo de su ultimo fallo.
            if state == JobState.FAILED and reason is not None:
                failures.append(FailureCount(FailureReason(reason), count))
        return QueueSummary(
            pending=count_of[JobState.PENDING],
            running=count_of[JobState.RUNNING],
            done=count_of[JobState.DONE],
            failed=count_of[JobState.FAILED],
            failures=sorted(failures, key=lambda each: (-each.count, each.reason)),
        )


class SqlJobsStore:
    def __init__(self, db: DbSession) -> None:
        self.jobs: JobRepository = SqlJobRepository(db)
        self.audit: AuditLog = SqlAuditLog(db)


def jobs_transaction(
    open_session: Callable[[], AbstractContextManager[DbSession]],
) -> JobsTransaction:
    return store_transaction(open_session, SqlJobsStore)
