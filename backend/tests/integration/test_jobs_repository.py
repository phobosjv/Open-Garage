"""La cola con SQLite real (TEST-R004)."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import pytest
from documents_support import NOW, Garage, Saved, a_document, add_model, open_garage, save

from app.container import Container
from app.contexts.jobs.domain.job import (
    FailureCount,
    FailureReason,
    Job,
    JobKind,
    JobPriority,
    JobState,
    QueueSummary,
)
from app.contexts.jobs.ports.repositories import JobsTransaction
from app.shared.pagination import Page

pytestmark = pytest.mark.usefixtures("no_initial_models")

PREPARE = JobKind.PREPARE_DOCUMENT
KINDS = [PREPARE]
MINUTE = timedelta(minutes=1)


@pytest.fixture
def garage(container: Container) -> Garage:
    return open_garage(container, "Norte", add_model(container, "Inventado"))


@pytest.fixture
def documents(container: Container, garage: Garage) -> list[str]:
    """Cuatro documentos guardados sin pasar por la cola."""
    with container.taxonomy_reading() as store:
        category = store.categories.list_page(Page(1)).items[0].id
    items = [a_document(garage, category, content) for content in ("uno", "dos", "tres", "cuatro")]
    save(container.documents_transaction, *items)
    return [item.id for item in items]


@pytest.fixture
def queue(container: Container) -> JobsTransaction:
    return container.jobs_transaction


def enqueue(
    queue: JobsTransaction, *documents: str, priority: JobPriority = JobPriority.NEW
) -> None:
    """Uno por minuto, empezando en NOW."""
    with queue() as store:
        for minute, document_id in enumerate(documents):
            store.jobs.enqueue(PREPARE, document_id, priority, NOW + minute * MINUTE)


def take(queue: JobsTransaction, minutes: float = 60) -> Job | None:
    with queue() as store:
        return store.jobs.take_next(KINDS, NOW + minutes * MINUTE)


def taken(queue: JobsTransaction, minutes: float = 60) -> Job:
    job = take(queue, minutes)
    assert job is not None
    return job


def finish(queue: JobsTransaction, job: Job) -> None:
    with queue() as store:
        store.jobs.save(job)


def leave(queue: JobsTransaction, document_id: str, state: JobState) -> None:
    """Deja el trabajo de ese documento en ese estado, como lo dejaria el worker."""
    enqueue(queue, document_id)
    if state is JobState.PENDING:
        return
    job = taken(queue)
    if state is JobState.DONE:
        finish(queue, job.done(NOW))
    if state is JobState.FAILED:
        finish(queue, job.failed(FailureReason.UNEXPECTED_ERROR, NOW, can_retry=False))


def summary(queue: JobsTransaction) -> QueueSummary:
    with queue() as store:
        return store.jobs.summary()


# --- Tomar


def test_job_is_taken_and_counts_the_attempt(queue: JobsTransaction, documents: list[str]) -> None:
    enqueue(queue, documents[0])

    job = taken(queue)

    assert job == Job(
        id=job.id,
        document_id=documents[0],
        kind=PREPARE,
        state=JobState.RUNNING,
        priority=JobPriority.NEW,
        attempts=1,
        reason=None,
        due_at=NOW,
        created_at=NOW,
        started_at=NOW + 60 * MINUTE,
        finished_at=None,
    )
    with queue() as store:
        assert store.jobs.find_running() == job


def test_jobs_are_taken_in_the_order_they_arrived(
    queue: JobsTransaction, documents: list[str]
) -> None:
    """AC-003."""
    order = [documents[index] for index in (2, 0, 3, 1)]
    enqueue(queue, *order)

    found = []
    for _ in order:
        job = taken(queue)
        found.append(job.document_id)
        finish(queue, job.done(NOW))

    assert found == order
    assert take(queue) is None


def test_new_documents_go_first(queue: JobsTransaction, documents: list[str]) -> None:
    """AC-101. Aunque los otros lleven mas tiempo esperando."""
    old, other, new, _ = documents
    enqueue(queue, old, other, priority=JobPriority.BULK)
    with queue() as store:
        store.jobs.enqueue(PREPARE, new, JobPriority.NEW, NOW + 30 * MINUTE)

    assert taken(queue).document_id == new


def test_waiting_job_does_not_hold_the_others(queue: JobsTransaction, documents: list[str]) -> None:
    """AC-102 y AC-201."""
    first, second, *_ = documents
    enqueue(queue, first, second)
    failed = taken(queue, minutes=1)
    after = failed.failed(FailureReason.UNEXPECTED_ERROR, NOW + 2 * MINUTE, can_retry=True)
    finish(queue, after)

    other = taken(queue, minutes=2)
    finish(queue, other.done(NOW))

    assert (failed.document_id, other.document_id) == (first, second)
    assert take(queue, minutes=2.9) is None
    again = taken(queue, minutes=3)
    assert (again.attempts, again.started_at, again.finished_at) == (2, NOW + 3 * MINUTE, None)


def test_never_two_at_once(queue: JobsTransaction, documents: list[str]) -> None:
    """AC-110."""
    enqueue(queue, *documents[:2])
    job = taken(queue)

    assert take(queue) is None

    finish(queue, job.done(NOW))
    assert taken(queue).document_id == documents[1]


def test_unknown_kinds_are_left_alone(
    queue: JobsTransaction, documents: list[str], saved: Saved
) -> None:
    """AC-107."""
    enqueue(queue, documents[0])
    before = saved()

    with queue() as store:
        assert store.jobs.take_next([], NOW + MINUTE) is None

    assert saved() == before


# --- Pedir otra vez


@pytest.mark.parametrize("state", [JobState.PENDING, JobState.DONE, JobState.FAILED])
def test_asking_again_starts_over(
    queue: JobsTransaction, documents: list[str], saved: Saved, state: JobState
) -> None:
    """AC-103."""
    leave(queue, documents[0], state)
    later = NOW + 90 * MINUTE

    with queue() as store:
        store.jobs.enqueue(PREPARE, documents[0], JobPriority.BULK, later)

    assert summary(queue) == QueueSummary(pending=1, running=0, done=0, failed=0, failures=[])
    [row] = saved()["job"]
    assert (row.attempts, row.started_at, row.finished_at) == (0, None, None)
    assert take(queue, minutes=89) is None
    job = taken(queue, minutes=90)
    assert (job.attempts, job.reason, job.priority) == (1, None, JobPriority.BULK)
    assert (job.created_at, job.due_at) == (NOW, later)


def test_asking_again_does_not_disturb_the_one_running(
    queue: JobsTransaction, documents: list[str], saved: Saved
) -> None:
    """AC-103."""
    leave(queue, documents[0], JobState.RUNNING)
    before = saved()

    enqueue(queue, documents[0])

    assert saved() == before


# --- Resumen y reintentos


def test_summary_counts_each_state_and_reason(queue: JobsTransaction, documents: list[str]) -> None:
    """AC-004. Primero el motivo mas repetido, y solo los de trabajos fallidos."""
    enqueue(queue, *documents)
    reasons = [
        FailureReason.INTERRUPTED,
        FailureReason.UNEXPECTED_ERROR,
        FailureReason.UNEXPECTED_ERROR,
    ]
    for reason in reasons:
        finish(queue, taken(queue).failed(reason, NOW, can_retry=False))
    finish(queue, taken(queue).interrupted(NOW))

    assert summary(queue) == QueueSummary(
        pending=1,
        running=0,
        done=0,
        failed=3,
        failures=[
            FailureCount(FailureReason.UNEXPECTED_ERROR, 2),
            FailureCount(FailureReason.INTERRUPTED, 1),
        ],
    )


def test_summary_tells_running_from_done(queue: JobsTransaction, documents: list[str]) -> None:
    """AC-004."""
    leave(queue, documents[0], JobState.DONE)
    leave(queue, documents[1], JobState.RUNNING)

    assert summary(queue) == QueueSummary(pending=0, running=1, done=1, failed=0, failures=[])


def test_empty_queue_is_all_zeros(queue: JobsTransaction) -> None:
    """AC-108."""
    assert take(queue) is None
    assert summary(queue) == QueueSummary(pending=0, running=0, done=0, failed=0, failures=[])


def test_only_failed_jobs_are_retried(
    container: Container, queue: JobsTransaction, documents: list[str]
) -> None:
    """AC-005."""
    states = [JobState.FAILED, JobState.DONE, JobState.FAILED, JobState.PENDING]
    for document_id, state in zip(documents, states, strict=True):
        leave(queue, document_id, state)
    later = NOW + 90 * MINUTE

    with queue() as store:
        assert store.jobs.retry_failed(later) == 2
        assert store.jobs.retry_failed(later) == 0

    assert summary(queue) == QueueSummary(pending=3, running=0, done=1, failed=0, failures=[])
    untouched = taken(queue, minutes=89)
    finish(queue, untouched.done(NOW))
    retried = taken(queue, minutes=90)
    assert untouched.document_id == documents[3]
    assert retried.document_id in (documents[0], documents[2])
    assert (retried.attempts, retried.reason, retried.due_at) == (1, None, later)


# --- Guardar


def test_job_comes_back_as_it_was_saved(queue: JobsTransaction, documents: list[str]) -> None:
    enqueue(queue, *documents[:2])
    job = taken(queue)
    changed = replace(
        job,
        attempts=3,
        reason=FailureReason.INTERRUPTED,
        due_at=NOW + MINUTE,
        started_at=NOW + 2 * MINUTE,
        finished_at=NOW + 3 * MINUTE,
    )

    finish(queue, changed)

    with queue() as store:
        assert store.jobs.find_running() == changed


def test_result_of_a_deleted_document_is_ignored(
    container: Container, garage: Garage, queue: JobsTransaction, documents: list[str]
) -> None:
    """AC-105."""
    enqueue(queue, *documents[:2])
    job = taken(queue)
    with container.documents_transaction() as store:
        store.documents.delete(garage.id, documents[0])

    finish(queue, job.done(NOW))

    assert summary(queue) == QueueSummary(pending=1, running=0, done=0, failed=0, failures=[])
    assert taken(queue).document_id == documents[1]
