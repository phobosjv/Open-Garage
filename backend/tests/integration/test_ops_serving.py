"""`copias` atiende los encargos, de uno en uno y por orden, con carpetas reales (TEST-R004).

AC-003, AC-107, AC-109, AC-201, AC-202, OPS-R010 y OPS-R012.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from identity_support import FakeClock
from ops_support import Install
from test_backup_service import FakeLog

from app.backup_service.main import run_once, start
from app.config import Settings
from app.container import Container
from app.contexts.ops.adapters.backup_folder import LocalBackupStore
from app.contexts.ops.adapters.live_data import LocalSourceFiles, SqliteLiveDatabase
from app.contexts.ops.adapters.state_db import SqliteOpsState
from app.contexts.ops.application.daily import DailyBackups
from app.contexts.ops.application.requests import QUEUE_RETRY_AFTER, ServeRequests
from app.contexts.ops.application.rotation import RotateBackups
from app.contexts.ops.application.taking import TakeBackup
from app.contexts.ops.domain.backup import (
    MIN_FREE_BYTES,
    Backup,
    BackupFailedError,
    BackupOrigin,
    FailureReason,
)
from app.contexts.ops.domain.request import BackupRequest, RequestKind, RequestStatus
from app.contexts.ops.domain.schedule import DailySchedule
from app.platform.migrations import migrate


@pytest.fixture
def install(tmp_path: Path) -> Install:
    return Install(tmp_path)


@pytest.fixture
def state(install: Install) -> SqliteOpsState:
    return SqliteOpsState(install.backups)


def serving(
    install: Install, state: SqliteOpsState, clock: FakeClock, store: LocalBackupStore | None = None
) -> ServeRequests:
    store = store or install.store()
    return ServeRequests(state, install.take(store), RotateBackups(store, UTC), clock)


def ask(
    state: SqliteOpsState, clock: FakeClock, kind: RequestKind = RequestKind.BACKUP
) -> BackupRequest:
    """Lo que deja la API. Cada uno, un segundo despues del anterior."""
    clock.advance(seconds=1)
    request = BackupRequest.new(kind, clock(), requested_by="cuenta-admin")
    state.enqueue(request)
    return request


def test_a_backup_asked_from_the_web_is_made(
    install: Install, state: SqliteOpsState, clock: FakeClock
) -> None:
    """AC-003: una copia `manual`, que queda en el encargo."""
    store = install.store()
    request = ask(state, clock)

    finished = serving(install, state, clock, store).run_next()

    [backup] = store.list()
    assert backup.origin is BackupOrigin.MANUAL
    assert finished == request.started(clock()).done(clock(), backup.id)
    assert state.get(request.id) == finished


def test_requests_wait_and_go_in_order(
    install: Install, state: SqliteOpsState, clock: FakeClock
) -> None:
    """AC-109: de uno en uno, en el orden en que se pidieron."""
    store = install.store()
    requests = [ask(state, clock) for _ in range(3)]
    serve = serving(install, state, clock, store)

    finished = [serve.run_next() for _ in range(4)]

    backups = store.list()
    assert finished[3] is None
    assert [each.id for each in finished if each] == [request.id for request in requests]
    assert [each.backup_id for each in finished if each] == [backup.id for backup in backups]


def test_nothing_starts_while_another_is_running(
    install: Install, state: SqliteOpsState, clock: FakeClock
) -> None:
    """OPS-R010: nunca hay dos encargos en curso."""
    ask(state, clock)
    waiting = ask(state, clock)
    assert state.take_next(clock()) is not None

    assert serving(install, state, clock).run_next() is None
    assert state.get(waiting.id) == waiting


def test_a_backup_that_does_not_fit_fails_with_its_reason(
    install: Install, state: SqliteOpsState, clock: FakeClock
) -> None:
    """AC-201: no se escribe nada, y el panel lo ve."""
    store = install.store(free=MIN_FREE_BYTES)
    request = ask(state, clock)

    finished = serving(install, state, clock, store).run_next()

    assert finished is not None
    assert (finished.status, finished.reason) == (RequestStatus.FAILED, FailureReason.STORAGE_FULL)
    assert store.list() == []
    assert install.contents() == []
    assert state.last_failure(clock() - timedelta(days=7)) == state.get(request.id)


def test_a_target_that_is_not_there_fails_with_its_reason(
    install: Install, clock: FakeClock, tmp_path: Path
) -> None:
    """AC-202: el disco de las copias no esta, pero estado.db si."""
    state = SqliteOpsState(tmp_path / "estado")
    gone = tmp_path / "disco-sin-montar"
    gone.write_text("no es una carpeta")
    ask(state, clock)

    finished = serving(install, state, clock, LocalBackupStore(gone)).run_next()

    assert finished is not None
    assert finished.reason is FailureReason.TARGET_UNAVAILABLE


def test_a_request_this_version_cannot_do_fails(
    install: Install, state: SqliteOpsState, clock: FakeClock
) -> None:
    ask(state, clock, RequestKind.EXPORT)
    finished = serving(install, state, clock).run_next()
    assert finished is not None
    assert finished.reason is FailureReason.UNEXPECTED_ERROR


class BrokenTake(TakeBackup):
    def run(self, origin: BackupOrigin, now: datetime) -> Backup:
        raise RuntimeError("algo inesperado")


def broken_take(install: Install, store: LocalBackupStore) -> BrokenTake:
    database = SqliteLiveDatabase(install.database)
    return BrokenTake(store, database, LocalSourceFiles(install.storage), "0.1.0")


def test_an_unexpected_error_is_recorded_and_goes_up(
    install: Install, state: SqliteOpsState, clock: FakeClock
) -> None:
    """Su detalle llega al registro del servidor; el encargo solo dice el motivo."""
    store = install.store()
    request = ask(state, clock)
    serve = ServeRequests(state, broken_take(install, store), RotateBackups(store, UTC), clock)

    with pytest.raises(RuntimeError):
        serve.run_next()

    failed = state.get(request.id)
    assert failed is not None
    assert (failed.status, failed.reason) == (RequestStatus.FAILED, FailureReason.UNEXPECTED_ERROR)


def test_an_unusable_state_is_not_asked_again_for_an_hour(
    install: Install, clock: FakeClock, tmp_path: Path
) -> None:
    """OPS-R012: un disco que no esta no llena los registros."""
    target = tmp_path / "estado"
    target.write_text("no es una carpeta")
    serve = serving(install, SqliteOpsState(target), clock)

    with pytest.raises(BackupFailedError) as failure:
        serve.run_next()
    assert failure.value.reason is FailureReason.TARGET_UNAVAILABLE

    clock.advance(seconds=QUEUE_RETRY_AFTER.total_seconds() - 1)
    assert serve.run_next() is None
    clock.advance(seconds=1)
    with pytest.raises(BackupFailedError):
        serve.run_next()

    target.unlink()
    clock.advance(seconds=QUEUE_RETRY_AFTER.total_seconds())
    assert serve.run_next() is None


def test_at_start_the_one_that_was_cut_has_failed(
    install: Install, state: SqliteOpsState, clock: FakeClock
) -> None:
    """AC-107: el encargo que estaba en curso falla con `interrupted`; los demas esperan."""
    cut, waiting = ask(state, clock), ask(state, clock)
    assert state.take_next(clock()) is not None

    [interrupted] = serving(install, state, clock).recover()

    assert interrupted.id == cut.id
    assert (interrupted.reason, interrupted.finished_at) == (FailureReason.INTERRUPTED, clock())
    assert state.get(cut.id) == interrupted
    assert state.get(waiting.id) == waiting


def test_at_start_finished_requests_of_last_month_go(
    install: Install, state: SqliteOpsState, clock: FakeClock
) -> None:
    old, recent = ask(state, clock), ask(state, clock)
    state.save(old.started(clock()).done(clock() - timedelta(days=31)))
    state.save(recent.started(clock()).done(clock() - timedelta(days=29)))

    assert serving(install, state, clock).recover() == []

    assert state.get(old.id) is None
    assert state.get(recent.id) is not None


# La diaria tambien queda como un encargo.

DAILY_AT = datetime(2026, 12, 22, 2, 0, tzinfo=UTC)


class WatchedTake(TakeBackup):
    """Apunta que encargos habia en curso mientras copiaba."""

    state: SqliteOpsState
    seen: list[BackupRequest]

    def run(self, origin: BackupOrigin, now: datetime) -> Backup:
        self.seen = list(self.state.open_requests())
        return super().run(origin, now)


def daily(state: SqliteOpsState, store: LocalBackupStore, take: TakeBackup) -> DailyBackups:
    schedule = DailySchedule(hour=2, zone=UTC)
    return DailyBackups(schedule, store, take, RotateBackups(store, UTC), state, lambda: DAILY_AT)


def test_the_daily_is_a_request_while_it_runs_and_after(
    install: Install, state: SqliteOpsState
) -> None:
    store = install.store()
    take = WatchedTake(
        store, SqliteLiveDatabase(install.database), LocalSourceFiles(install.storage), "0.1.0"
    )
    take.state = state

    backup = daily(state, store, take).run_if_due(DAILY_AT)

    assert backup is not None
    [running] = take.seen
    assert (running.kind, running.status, running.requested_by) == (
        RequestKind.BACKUP,
        RequestStatus.RUNNING,
        None,
    )
    assert state.get(running.id) == running.done(DAILY_AT, backup.id)
    assert state.open_requests() == []


def test_a_failed_daily_is_seen_in_the_panel(install: Install, state: SqliteOpsState) -> None:
    """AC-201 en la diaria: falla con su motivo, y el motivo queda en el encargo."""
    store = install.store(free=MIN_FREE_BYTES)

    with pytest.raises(BackupFailedError) as failure:
        daily(state, store, install.take(store)).run_if_due(DAILY_AT)

    assert failure.value.reason is FailureReason.STORAGE_FULL
    failed = state.last_failure(DAILY_AT - timedelta(days=7))
    assert failed is not None
    assert (failed.reason, failed.requested_by) == (FailureReason.STORAGE_FULL, None)


def test_an_unexpected_error_in_the_daily_is_recorded(
    install: Install, state: SqliteOpsState
) -> None:
    store = install.store()

    with pytest.raises(RuntimeError):
        daily(state, store, broken_take(install, store)).run_if_due(DAILY_AT)

    failed = state.last_failure(DAILY_AT - timedelta(days=7))
    assert failed is not None
    assert failed.reason is FailureReason.UNEXPECTED_ERROR


# El servicio: lo que deja en el registro.

NOW = datetime(2026, 12, 26, 9, 0, tzinfo=UTC)


class Serving:
    """Lo que haria ServeRequests, sin hacerlo."""

    def __init__(self, result: BackupRequest | Exception | None) -> None:
        self.result = result

    def run_next(self) -> BackupRequest | None:
        if isinstance(self.result, Exception):
            raise self.result
        return self.result

    def recover(self) -> list[BackupRequest]:
        return [self.run_next()] if self.result else []


@pytest.fixture
def container(settings: Settings) -> Container:
    """La diaria es a las 23:00: a esta hora no toca."""
    migrate(settings)
    return Container(settings.model_copy(update={"backup_hour": 23}), clock=lambda: NOW)


def test_the_service_makes_a_backup_asked_from_the_web(container: Container) -> None:
    request = BackupRequest.new(RequestKind.BACKUP, NOW, requested_by="cuenta-admin")
    container.ops_state.enqueue(request)
    log = FakeLog()

    run_once(container, log)
    run_once(container, log)

    [backup] = container.backup_store.list()
    assert backup.origin is BackupOrigin.MANUAL
    assert log.events == [("info", "request_done", {"kind": "backup", "backup": backup.id})]


def finished(reason: FailureReason) -> BackupRequest:
    request = BackupRequest.new(RequestKind.BACKUP, NOW).started(NOW)
    return request.failed(NOW, reason)


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        (
            finished(FailureReason.STORAGE_FULL),
            ("warning", "request_failed", {"kind": "backup", "reason": "storage_full"}),
        ),
        (
            BackupFailedError(FailureReason.TARGET_UNAVAILABLE),
            ("warning", "requests_unavailable", {"reason": "target_unavailable"}),
        ),
        (RuntimeError("algo inesperado"), ("exception", "request_error", {})),
    ],
)
def test_the_service_logs_only_the_reason(
    container: Container,
    result: BackupRequest | Exception,
    expected: tuple[str, str, dict[str, Any]],
) -> None:
    container.__dict__["serve_requests"] = Serving(result)
    log = FakeLog()
    run_once(container, log)
    assert log.events == [expected]


def test_at_start_an_unusable_state_leaves_its_reason(container: Container) -> None:
    container.__dict__["serve_requests"] = Serving(
        BackupFailedError(FailureReason.TARGET_UNAVAILABLE)
    )
    log = FakeLog()
    start(container, log)
    assert log.events == [("warning", "requests_unavailable", {"reason": "target_unavailable"})]


def test_at_start_a_running_request_is_marked_as_cut(container: Container) -> None:
    """AC-107 en el servicio: con estado.db de verdad."""
    request = BackupRequest.new(RequestKind.BACKUP, NOW, requested_by="cuenta-admin")
    container.ops_state.enqueue(request)
    assert container.ops_state.take_next(NOW) is not None
    log = FakeLog()

    start(container, log)

    cut = container.ops_state.get(request.id)
    assert cut is not None
    assert cut.reason is FailureReason.INTERRUPTED
    assert log.events == [("warning", "request_interrupted", {"kind": "backup"})]
