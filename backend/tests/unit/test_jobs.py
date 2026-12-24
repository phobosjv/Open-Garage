"""Que pasa con un trabajo cuando sale bien, falla o se corta (TEST-R003)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from app.contexts.jobs.domain.job import (
    MAX_ATTEMPTS,
    FailureReason,
    Job,
    JobKind,
    JobPriority,
    JobState,
    Progress,
    ProgressState,
)

NOW = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
LATER = NOW + timedelta(minutes=3)


def a_running_job(attempts: int = 1, reason: FailureReason | None = None) -> Job:
    return Job(
        id="trabajo",
        document_id="documento",
        kind=JobKind.PREPARE_DOCUMENT,
        state=JobState.RUNNING,
        priority=JobPriority.NEW,
        attempts=attempts,
        reason=reason,
        due_at=NOW,
        created_at=NOW,
        started_at=NOW,
        finished_at=None,
    )


def test_job_that_goes_well_forgets_previous_failures() -> None:
    """AC-002 y AC-201."""
    job = a_running_job(attempts=2, reason=FailureReason.INTERRUPTED)

    done = job.done(LATER)

    assert done == replace(job, state=JobState.DONE, reason=None, finished_at=LATER)


@pytest.mark.parametrize(("attempts", "minutes"), [(1, 1), (2, 5), (3, 25)])
def test_failed_job_waits_longer_each_time(attempts: int, minutes: int) -> None:
    """AC-201."""
    job = a_running_job(attempts)

    failed = job.failed(FailureReason.UNEXPECTED_ERROR, LATER, can_retry=True)

    assert failed == replace(
        job,
        state=JobState.PENDING,
        reason=FailureReason.UNEXPECTED_ERROR,
        due_at=LATER + timedelta(minutes=minutes),
        finished_at=LATER,
    )


def test_fourth_failure_is_the_last() -> None:
    """AC-202."""
    job = a_running_job(MAX_ATTEMPTS)

    failed = job.failed(FailureReason.UNEXPECTED_ERROR, LATER, can_retry=True)

    assert MAX_ATTEMPTS == 4
    assert failed == replace(
        job,
        state=JobState.FAILED,
        reason=FailureReason.UNEXPECTED_ERROR,
        finished_at=LATER,
    )


def test_hopeless_failure_is_not_retried() -> None:
    """AC-203."""
    failed = a_running_job().failed(FailureReason.UNEXPECTED_ERROR, LATER, can_retry=False)

    assert (failed.state, failed.attempts) == (JobState.FAILED, 1)


@pytest.mark.parametrize(
    ("attempts", "state"), [(1, JobState.PENDING), (MAX_ATTEMPTS, JobState.FAILED)]
)
def test_power_cut_counts_as_an_attempt(attempts: int, state: JobState) -> None:
    """AC-204."""
    interrupted = a_running_job(attempts).interrupted(LATER)

    assert (interrupted.state, interrupted.attempts) == (state, attempts)
    assert interrupted.reason is FailureReason.INTERRUPTED


def test_orderly_stop_does_not_count() -> None:
    """AC-109. Tampoco espera ni pierde el motivo del fallo anterior."""
    job = a_running_job(MAX_ATTEMPTS, FailureReason.UNEXPECTED_ERROR)

    stopped = job.stopped(LATER)

    assert stopped == replace(
        job, state=JobState.PENDING, attempts=MAX_ATTEMPTS - 1, finished_at=LATER
    )


def test_pause_does_not_count_and_forgets_the_last_failure() -> None:
    """AC-102 de `ingestion`. Conserva su turno: `due_at` no cambia."""
    job = a_running_job(attempts=2, reason=FailureReason.INTERRUPTED)

    paused = job.paused(LATER)

    assert paused == replace(
        job, state=JobState.PENDING, attempts=1, reason=None, finished_at=LATER
    )


def _in(state: JobState, reason: FailureReason | None = None) -> Job:
    return replace(a_running_job(), state=state, reason=reason)


_LOST, _BROKEN = FailureReason.INTERRUPTED, FailureReason.UNEXPECTED_ERROR


@pytest.mark.parametrize(
    ("jobs", "expected"),
    [
        ([], Progress(ProgressState.READY)),
        ([_in(JobState.DONE)], Progress(ProgressState.READY)),
        ([_in(JobState.RUNNING)], Progress(ProgressState.PENDING)),
        ([_in(JobState.DONE), _in(JobState.PENDING)], Progress(ProgressState.PENDING)),
        ([_in(JobState.PENDING, _LOST)], Progress(ProgressState.PENDING, _LOST)),
        (
            [_in(JobState.DONE), _in(JobState.FAILED, _BROKEN)],
            Progress(ProgressState.FAILED, _BROKEN),
        ),
        ([_in(JobState.FAILED, _BROKEN), _in(JobState.PENDING)], Progress(ProgressState.PENDING)),
    ],
)
def test_progress_of_a_document_gathers_all_its_jobs(jobs: list[Job], expected: Progress) -> None:
    """AC-009 de `ingestion`."""
    assert Progress.of(jobs) == expected
