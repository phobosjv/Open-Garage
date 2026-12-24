"""La cola vista desde un documento, y el trabajo lento por tandas (E7)."""

from __future__ import annotations

from datetime import timedelta

import pytest
from documents_support import NOW, Saved, a_document, add_model, open_garage, save
from jobs_support import FakeHandler, NewRunner, UploadOne, job_of, log_lines

from app.container import Container
from app.contexts.jobs.adapters.other_contexts import SqlPreparationQueue
from app.contexts.jobs.domain.job import (
    FailureReason,
    Job,
    JobKind,
    JobPriority,
    JobState,
    Progress,
    ProgressState,
)
from app.contexts.jobs.ports.handlers import JobPausedError
from app.contexts.jobs.ports.repositories import JobsTransaction
from app.shared.pagination import Page

pytestmark = pytest.mark.usefixtures("no_initial_models")

PREPARE, OCR = JobKind.PREPARE_DOCUMENT, JobKind.READ_SCANNED_PAGES
MINUTE = timedelta(minutes=1)


@pytest.fixture
def documents(container: Container) -> list[str]:
    """Tres, sin ningun trabajo."""
    garage = open_garage(container, "Norte", add_model(container, "Inventado"))
    with container.taxonomy_reading() as store:
        category = store.categories.list_page(Page(1)).items[0].id
    items = [a_document(garage, category, content) for content in ("uno", "dos", "tres")]
    save(container.documents_transaction, *items)
    return [item.id for item in items]


@pytest.fixture
def queue(container: Container) -> JobsTransaction:
    return container.jobs_transaction


def enqueue(queue: JobsTransaction, kind: JobKind, document_id: str, minute: int = 0) -> None:
    priority = JobPriority.SLOW if kind is OCR else JobPriority.BULK
    with queue() as store:
        store.jobs.enqueue(kind, document_id, priority, NOW + minute * MINUTE)


def take(queue: JobsTransaction) -> Job:
    with queue() as store:
        job = store.jobs.take_next(list(JobKind), NOW + 60 * MINUTE)
    assert job is not None
    return job


def save_job(queue: JobsTransaction, job: Job) -> None:
    with queue() as store:
        store.jobs.save(job)


def break_next(queue: JobsTransaction) -> None:
    job = take(queue)
    save_job(queue, job.failed(FailureReason.UNEXPECTED_ERROR, NOW, can_retry=False))


# --- Por tandas


def test_slow_work_goes_last_and_keeps_its_turn(
    queue: JobsTransaction, documents: list[str]
) -> None:
    """AC-102 de `ingestion`. Tambien detras de lo que se pide mucho despues."""
    first, second, quick = documents
    enqueue(queue, OCR, first)
    enqueue(queue, OCR, second, minute=1)
    reading = take(queue)
    enqueue(queue, PREPARE, quick, minute=50)

    save_job(queue, reading.paused(NOW + 2 * MINUTE))

    order = []
    for _ in range(3):
        job = take(queue)
        order.append((job.kind, job.document_id, job.attempts))
        save_job(queue, job.done(NOW))
    assert order == [(PREPARE, quick, 1), (OCR, first, 1), (OCR, second, 1)]


def test_worker_leaves_a_paused_job_waiting(
    app_container: Container,
    runner_with: NewRunner,
    upload_one: UploadOne,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-102 de `ingestion`: ninguna tanda gasta intentos."""
    document = upload_one("uno")
    runner = runner_with(FakeHandler(*[JobPausedError()] * 6))
    capsys.readouterr()

    for _ in range(6):
        assert runner.run_next() is True
        assert job_of(app_container, document) == {
            "state": "pending",
            "attempts": 0,
            "reason": None,
        }
    runner.run_next()

    assert job_of(app_container, document)["state"] == "done"
    paused = log_lines(capsys, "job_paused")
    assert len(paused) == 6
    assert paused[0].keys() >= {"job_id", "kind", "attempt", "duration_ms"}
    assert paused[0]["level"] == "info"


# --- Lo que `documents` pregunta y pide


def progress(container: Container, documents: list[str], *kinds: JobKind) -> list[Progress]:
    with container.session_factory() as session:
        found = SqlPreparationQueue(session, kinds).progress(documents)
    assert list(found) == documents
    return [found[each] for each in documents]


def test_progress_is_told_document_by_document(
    container: Container, queue: JobsTransaction, documents: list[str]
) -> None:
    """AC-009 de `ingestion`. El tercero no tiene ningun trabajo."""
    broken, waiting, _ = documents
    enqueue(queue, PREPARE, broken)
    break_next(queue)
    enqueue(queue, PREPARE, waiting)

    assert progress(container, documents, PREPARE, OCR) == [
        Progress(ProgressState.FAILED, FailureReason.UNEXPECTED_ERROR),
        Progress(ProgressState.PENDING),
        Progress(ProgressState.READY),
    ]


def test_work_that_nobody_does_is_not_waited_for(
    container: Container, queue: JobsTransaction, documents: list[str]
) -> None:
    """AC-302 de `ingestion`."""
    enqueue(queue, OCR, documents[0])

    assert progress(container, documents[:1], PREPARE) == [Progress(ProgressState.READY)]
    assert progress(container, documents[:1], PREPARE, OCR) == [Progress(ProgressState.PENDING)]


def test_only_what_failed_of_that_document_is_retried(
    container: Container, queue: JobsTransaction, documents: list[str], saved: Saved
) -> None:
    """AC-010 y AC-211 de `ingestion`."""
    mine, other, _ = documents
    enqueue(queue, PREPARE, mine)
    save_job(queue, take(queue).done(NOW))
    for document_id in (mine, other):
        enqueue(queue, OCR, document_id)
        break_next(queue)
    before = {row.id: row for row in saved()["job"]}

    with queue() as store:
        store.jobs.retry_failed_of(mine, NOW + 5 * MINUTE)

    [changed] = [row for row in saved()["job"] if row != before[row.id]]
    assert (changed.document_id, changed.kind, changed.state) == (mine, OCR, JobState.PENDING)
    assert (changed.attempts, changed.reason, changed.due_at) == (0, None, NOW + 5 * MINUTE)
    assert changed.priority == JobPriority.SLOW


def test_jobs_are_listed_by_document(queue: JobsTransaction, documents: list[str]) -> None:
    for document_id in documents:
        enqueue(queue, PREPARE, document_id)
    enqueue(queue, OCR, documents[0])

    with queue() as store:
        found = store.jobs.list_of(documents[:2])
        assert store.jobs.list_of([]) == []

    expected = {(documents[0], PREPARE), (documents[0], OCR), (documents[1], PREPARE)}
    assert {(job.document_id, job.kind) for job in found} == expected
    assert len(found) == 3
