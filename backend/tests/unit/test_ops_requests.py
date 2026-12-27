"""Un encargo a `copias` y sus pasos, sin disco ni base de datos (TEST-R003)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest

from app.contexts.ops.domain.backup import FailureReason
from app.contexts.ops.domain.request import (
    BackupRequest,
    RequestKind,
    RequestStatus,
    RequestStepError,
)

NOW = datetime(2026, 12, 26, 9, 0, tzinfo=UTC)
LATER = NOW + timedelta(minutes=3)


def pending() -> BackupRequest:
    return BackupRequest.new(RequestKind.BACKUP, NOW, requested_by="cuenta-admin")


def test_a_new_request_waits_its_turn() -> None:
    request = BackupRequest.new(
        RequestKind.EXPORT, NOW, requested_by="cuenta-admin", backup_id="20261226T020000Z-diaria"
    )

    assert request.status is RequestStatus.PENDING
    assert request.kind is RequestKind.EXPORT
    assert request.requested_at == NOW
    assert request.requested_by == "cuenta-admin"
    assert request.backup_id == "20261226T020000Z-diaria"
    assert (request.reason, request.started_at, request.finished_at) == (None, None, None)
    assert request.is_open


def test_each_request_has_its_own_id() -> None:
    assert pending().id != pending().id


def test_the_daily_is_requested_by_nobody() -> None:
    assert BackupRequest.new(RequestKind.BACKUP, NOW).requested_by is None


def test_a_request_starts_and_finishes_with_the_backup_it_left() -> None:
    running = pending().started(NOW)
    assert running.status is RequestStatus.RUNNING
    assert running.started_at == NOW
    assert running.is_open

    done = running.done(LATER, "20261226T090000Z-manual")
    assert done.status is RequestStatus.DONE
    assert done.finished_at == LATER
    assert done.backup_id == "20261226T090000Z-manual"
    assert done.reason is None
    assert not done.is_open


def test_finishing_without_a_new_backup_keeps_the_one_it_was_about() -> None:
    request = BackupRequest.new(RequestKind.EXPORT, NOW, backup_id="20261226T020000Z-diaria")
    assert request.started(NOW).done(LATER).backup_id == "20261226T020000Z-diaria"


def test_a_failed_request_keeps_only_its_reason() -> None:
    failed = pending().started(NOW).failed(LATER, FailureReason.STORAGE_FULL)

    assert failed.status is RequestStatus.FAILED
    assert failed.reason is FailureReason.STORAGE_FULL
    assert failed.finished_at == LATER
    assert not failed.is_open


@pytest.mark.parametrize(
    "step",
    [
        lambda request: request.done(LATER),
        lambda request: request.failed(LATER, FailureReason.INTERRUPTED),
        lambda request: request.started(NOW).started(NOW),
        lambda request: request.started(NOW).done(LATER).failed(LATER, FailureReason.DAMAGED),
        lambda request: request.started(NOW).failed(LATER, FailureReason.DAMAGED).done(LATER),
    ],
    ids=[
        "terminar sin empezar",
        "fallar sin empezar",
        "empezar dos veces",
        "fallar hecho",
        "hacer fallido",
    ],
)
def test_a_step_out_of_turn_is_refused(step: Callable[[BackupRequest], BackupRequest]) -> None:
    with pytest.raises(RequestStepError):
        step(pending())


# --- Hasta donde llego una restauracion (AC-108)


def restoring() -> BackupRequest:
    request = BackupRequest.new(RequestKind.RESTORE, NOW, backup_id="20261225T030000Z-diaria")
    return request.started(NOW)


def test_a_restoration_notes_its_previous_backup_and_then_the_replacing() -> None:
    noted = restoring().with_previous("20261226T090000Z-previa")
    replacing = noted.replacing()

    assert (noted.previous_backup_id, noted.replacing_database) == (
        "20261226T090000Z-previa",
        False,
    )
    assert (replacing.previous_backup_id, replacing.replacing_database) == (
        "20261226T090000Z-previa",
        True,
    )
    assert replacing.done(LATER).replacing_database


def test_a_new_request_has_no_progress() -> None:
    request = restoring()
    assert (request.previous_backup_id, request.replacing_database) == (None, False)


@pytest.mark.parametrize(
    "step",
    [
        lambda request: request.replacing(),
        lambda request: BackupRequest.new(RequestKind.RESTORE, NOW).with_previous("x"),
        lambda request: request.done(LATER).with_previous("x"),
        lambda request: BackupRequest.new(RequestKind.BACKUP, NOW).started(NOW).with_previous("x"),
    ],
    ids=[
        "sustituir sin copia previa",
        "copia previa sin empezar",
        "copia previa ya terminada",
        "copia previa de una copia",
    ],
)
def test_a_restoration_step_out_of_turn_is_refused(
    step: Callable[[BackupRequest], BackupRequest],
) -> None:
    with pytest.raises(RequestStepError):
        step(restoring())
