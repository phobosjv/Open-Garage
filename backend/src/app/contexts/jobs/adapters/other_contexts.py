"""Lo que otros contextos piden sobre la cola (ARCH-R002). Lo une `container.py`."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Mapping
from datetime import datetime

from sqlalchemy.orm import Session as DbSession

from app.contexts.jobs.adapters.repositories import SqlJobRepository
from app.contexts.jobs.domain.job import Job, JobKind, Progress


class SqlPreparationQueue:
    """Cumple el puerto `PreparationQueue` de `documents`.

    `kinds` son los trabajos que alguien hace. Los demas esperan en la cola, y no por eso esta
    pendiente el documento (ARCH-R008).
    """

    def __init__(self, db: DbSession, kinds: Collection[JobKind]) -> None:
        self._jobs = SqlJobRepository(db)
        self._kinds = kinds

    def progress(self, document_ids: Collection[str]) -> Mapping[str, Progress]:
        jobs_of: defaultdict[str, list[Job]] = defaultdict(list)
        for job in self._jobs.list_of(document_ids):
            if job.kind in self._kinds:
                jobs_of[job.document_id].append(job)
        return {each: Progress.of(jobs_of[each]) for each in document_ids}

    def retry_failed(self, document_id: str, now: datetime) -> None:
        self._jobs.retry_failed_of(document_id, now)
