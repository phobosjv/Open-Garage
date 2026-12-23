"""Lo que se sube entra en la cola (JOB-R001)."""

from __future__ import annotations

from datetime import datetime

from app.contexts.jobs.domain.job import JobKind, JobPriority
from app.contexts.jobs.ports.repositories import JobRepository


def enqueue_new_document(jobs: JobRepository, document_id: str, now: datetime) -> None:
    """`jobs` escribe en la transaccion que guarda el documento: o los dos, o ninguno."""
    jobs.enqueue(JobKind.PREPARE_DOCUMENT, document_id, JobPriority.NEW, now)
