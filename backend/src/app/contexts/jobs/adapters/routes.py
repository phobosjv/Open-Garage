"""Rutas de la cola. Ninguna dice de que documento ni de que taller es un trabajo (JOB-R007)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.contexts.jobs.application.queue import Queue
from app.contexts.jobs.domain.job import QueueSummary
from app.platform.auth import require_role
from app.platform.http import API_PREFIX
from app.shared.principal import Principal, Role

_Admin = Annotated[Principal, Depends(require_role(Role.ADMIN))]


class FailureResponse(BaseModel):
    # Texto libre en el contrato: apareceran motivos nuevos.
    reason: str
    count: int


class QueueResponse(BaseModel):
    pending: int
    running: int
    done: int
    failed: int
    failures: list[FailureResponse]


def _describe(summary: QueueSummary) -> QueueResponse:
    return QueueResponse(
        pending=summary.pending,
        running=summary.running,
        done=summary.done,
        failed=summary.failed,
        failures=[
            FailureResponse(reason=failure.reason, count=failure.count)
            for failure in summary.failures
        ],
    )


def create_jobs_router(queue: Queue) -> APIRouter:
    router = APIRouter(prefix=f"{API_PREFIX}/jobs", tags=["trabajos"])

    @router.get("/summary", summary="Cuántos trabajos hay y por qué fallan")
    def get_summary(actor: _Admin) -> QueueResponse:
        return _describe(queue.summary(actor))

    @router.post("/retries", summary="Reintentar todos los trabajos fallidos")
    def retry_failed(actor: _Admin) -> QueueResponse:
        return _describe(queue.retry_failed(actor))

    return router
