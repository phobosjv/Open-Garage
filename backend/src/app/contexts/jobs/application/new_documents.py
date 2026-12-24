"""Lo que se sube entra en la cola (JOB-R001), y despues sus paginas escaneadas (ING-R003)."""

from __future__ import annotations

from datetime import datetime

from app.contexts.jobs.domain.job import JobKind, JobPriority
from app.contexts.jobs.ports.repositories import JobRepository


def enqueue_new_document(jobs: JobRepository, document_id: str, now: datetime) -> None:
    """`jobs` escribe en la transaccion que guarda el documento: o los dos, o ninguno."""
    jobs.enqueue(JobKind.PREPARE_DOCUMENT, document_id, JobPriority.NEW, now)


def enqueue_scanned_pages(jobs: JobRepository, document_id: str, now: datetime) -> None:
    jobs.enqueue(JobKind.READ_SCANNED_PAGES, document_id, JobPriority.SLOW, now)
