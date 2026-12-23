"""El worker como lo ejecuta Docker: lo paran, o se corta sin avisar."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from documents_support import a_document, add_model, open_garage, save

from app.container import Container
from app.contexts.jobs.domain.job import FailureReason, Job, JobKind, JobPriority, JobState
from app.shared.clock import utc_now
from app.shared.pagination import Page

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[1] / "src"
PATIENCE_SECONDS = 60

Worker = subprocess.Popen[str]


@pytest.fixture
def start(container: Container, tmp_path: Path) -> Iterator[Callable[[str], Worker]]:
    """Los que sigan en marcha al terminar la prueba se cortan. Los que se cuelgan, tambien."""
    settings = container.settings
    env = os.environ | {
        "PYTHONPATH": str(SRC),
        "SECRET_KEY": settings.secret_key.get_secret_value(),
        "DATABASE_PATH": str(settings.database_path),
        "STORAGE_ROOT": str(settings.storage_root),
        "LOG_LEVEL": "INFO",
    }
    started: list[tuple[Worker, threading.Timer]] = []

    def start_worker(handler: str) -> Worker:
        command = [sys.executable, str(HERE / "worker_with_handler.py"), handler]
        worker = subprocess.Popen(command, cwd=tmp_path, env=env, stdout=subprocess.PIPE, text=True)
        limit = threading.Timer(PATIENCE_SECONDS, worker.kill)
        limit.start()
        started.append((worker, limit))
        return worker

    yield start_worker
    for worker, limit in started:
        limit.cancel()
        worker.kill()
        worker.communicate()


@pytest.fixture
def pending(container: Container, no_initial_models: None) -> None:
    """Un documento cuyo trabajo ya ha fallado tres veces."""
    garage = open_garage(container, "Norte", add_model(container, "Inventado"))
    with container.taxonomy_reading() as store:
        category = store.categories.list_page(Page(1)).items[0].id
    document = a_document(garage, category)
    save(container.documents_transaction, document)
    now = utc_now()
    with container.jobs_transaction() as store:
        store.jobs.enqueue(JobKind.PREPARE_DOCUMENT, document.id, JobPriority.NEW, now)
        job = store.jobs.take_next(list(JobKind), now)
        assert job is not None
        reason = FailureReason.UNEXPECTED_ERROR
        store.jobs.save(replace(job, state=JobState.PENDING, attempts=3, reason=reason))


def wait_for(worker: Worker, event: str) -> None:
    assert worker.stdout is not None
    assert any(f'"event": "{event}"' in line for line in worker.stdout), f"no llega {event}"


def current(container: Container) -> Job:
    """El unico trabajo que hay. Lo deja como estaba."""
    with container.jobs_reading() as store:
        running = store.jobs.find_running()
    if running is not None:
        return running
    with pytest.raises(RuntimeError), container.jobs_transaction() as store:
        job = store.jobs.take_next(list(JobKind), utc_now())
        assert job is not None
        raise RuntimeError("para no guardar nada")
    return replace(job, state=JobState.PENDING, attempts=job.attempts - 1)


@pytest.mark.usefixtures("pending")
@pytest.mark.skipif(sys.platform == "win32", reason="Windows no puede pedirlo: solo cortarlo")
def test_worker_stops_in_the_middle_of_a_job(
    container: Container, start: Callable[[str], Worker]
) -> None:
    """AC-109, y AC-103 de cimientos."""
    worker = start("endless")
    wait_for(worker, "job_started")
    asked_at = time.monotonic()
    worker.send_signal(signal.SIGTERM)
    wait_for(worker, "worker_stopped")

    assert worker.wait(timeout=10) == 0
    assert time.monotonic() - asked_at < 10
    stopped = current(container)
    assert (stopped.state, stopped.attempts) == (JobState.PENDING, 3)

    wait_for(start("quick"), "job_done")

    with container.jobs_reading() as store:
        assert store.jobs.summary().done == 1


@pytest.mark.usefixtures("pending")
def test_job_cut_in_its_last_attempt_is_not_repeated(
    container: Container, start: Callable[[str], Worker]
) -> None:
    """AC-204: si fuera el documento quien tumba el worker, lo tumbaria para siempre."""
    worker = start("endless")
    wait_for(worker, "job_started")
    worker.kill()
    worker.wait(timeout=10)
    cut = current(container)
    assert (cut.state, cut.attempts) == (JobState.RUNNING, 4)

    wait_for(start("quick"), "job_interrupted")

    with container.jobs_reading() as store:
        summary = store.jobs.summary()
    assert (summary.failed, summary.failures[0].reason) == (1, FailureReason.INTERRUPTED)
