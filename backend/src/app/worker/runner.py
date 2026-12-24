"""Hace el siguiente trabajo de la cola y anota como ha ido.

Tomarlo y anotarlo son dos transacciones cortas. Entre medias no hay ninguna abierta: hacer el
trabajo puede tardar minutos (PERS-R002).
"""

from __future__ import annotations

import logging
import time
import traceback
from pathlib import Path

from structlog.contextvars import bound_contextvars

from app.contexts.jobs.domain.job import FailureReason, Job, JobState
from app.contexts.jobs.ports.handlers import (
    JobFailedError,
    JobHandlers,
    JobPausedError,
    JobStoppedError,
    StopRequested,
)
from app.contexts.jobs.ports.repositories import JobsTransaction
from app.platform.logging import get_logger
from app.shared.clock import Clock

_Facts = dict[str, object]


def _identify(job: Job) -> _Facts:
    return {"job_id": job.id, "kind": job.kind, "attempt": job.attempts}


def _describe_failure(job: Job) -> _Facts:
    return {"reason": job.reason, "will_retry": job.state is JobState.PENDING}


def _locate(error: Exception) -> _Facts:
    """Que error y donde, pero no su texto: puede llevar datos del documento (DATA-R002)."""
    calls = traceback.extract_tb(error.__traceback__)
    where = [f"{Path(call.filename).name}:{call.lineno} {call.name}" for call in calls]
    return {"error": type(error).__name__, "where": where}


class JobRunner:
    def __init__(
        self,
        transaction: JobsTransaction,
        handlers: JobHandlers,
        clock: Clock,
        stop_requested: StopRequested,
    ) -> None:
        self._transaction = transaction
        self._handlers = handlers
        self._clock = clock
        self._stop_requested = stop_requested
        self._log = get_logger("worker")

    def run_next(self) -> bool:
        """Falso si no habia nada que hacer."""
        job = self._take()
        if job is None:
            return False
        self._log.info("job_started", **_identify(job))
        started_at = time.perf_counter()
        event, after, facts = self._do(job)
        duration_ms = round((time.perf_counter() - started_at) * 1000)
        with self._transaction() as store:
            store.jobs.save(after)
        level = logging.WARNING if event == "job_failed" else logging.INFO
        self._log.log(level, event, **_identify(job), duration_ms=duration_ms, **facts)
        return True

    def _take(self) -> Job | None:
        """Solo hay un worker: si ya habia uno en curso, es que se corto a la mitad (JOB-R005)."""
        now = self._clock()
        with self._transaction() as store:
            lost = store.jobs.find_running()
            if lost is not None:
                lost = lost.interrupted(now)
                store.jobs.save(lost)
            job = store.jobs.take_next(list(self._handlers), now)
        if lost is not None:
            self._log.warning("job_interrupted", **_identify(lost), **_describe_failure(lost))
        return job

    def _do(self, job: Job) -> tuple[str, Job, _Facts]:
        """No anota nada aqui dentro: si fallara, su error arrastraria el texto de este."""
        try:
            with bound_contextvars(job_id=job.id):
                self._handlers[job.kind].run(job.document_id, self._stop_requested)
        except JobStoppedError:
            return "job_stopped", job.stopped(self._clock()), {}
        except JobPausedError:
            return "job_paused", job.paused(self._clock()), {}
        except JobFailedError as error:
            failed = job.failed(error.reason, self._clock(), can_retry=error.can_retry)
            return "job_failed", failed, _describe_failure(failed)
        except Exception as error:
            reason = FailureReason.UNEXPECTED_ERROR
            failed = job.failed(reason, self._clock(), can_retry=True)
            return "job_failed", failed, {**_describe_failure(failed), **_locate(error)}
        return "job_done", job.done(self._clock()), {}
