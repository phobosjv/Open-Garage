"""El servicio `copias`: hace la diaria, no se cae y se detiene limpiamente (ADR-0024)."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from app.backup_service.main import run_once, start
from app.config import Settings
from app.container import Container
from app.contexts.ops.domain.backup import Backup, BackupFailedError, BackupOrigin, FailureReason
from app.platform.migrations import migrate

SRC = Path(__file__).resolve().parents[2] / "src"
NOW = datetime(2026, 12, 26, 9, 0, tzinfo=UTC)


class FakeLog:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, dict[str, Any]]] = []

    def info(self, event: str, **values: Any) -> None:
        self.events.append(("info", event, values))

    def warning(self, event: str, **values: Any) -> None:
        self.events.append(("warning", event, values))

    def exception(self, event: str, **values: Any) -> None:
        self.events.append(("exception", event, values))


class Failing:
    def __init__(self, error: Exception) -> None:
        self.error = error

    def run_if_due(self, now: datetime) -> Backup | None:
        raise self.error


@pytest.fixture
def container(settings: Settings) -> Container:
    migrate(settings)
    return Container(settings.model_copy(update={"backup_hour": 0}), clock=lambda: NOW)


def test_daily_backup_is_logged_by_its_name(container: Container) -> None:
    log = FakeLog()
    run_once(container, log)
    run_once(container, log)

    backups = container.backup_store.list()
    assert [each.origin for each in backups] == [BackupOrigin.DAILY]
    assert log.events == [("info", "backup_done", {"backup": backups[0].id})]


def test_a_failure_leaves_only_its_reason(container: Container) -> None:
    log = FakeLog()
    container.__dict__["daily_backups"] = Failing(BackupFailedError(FailureReason.STORAGE_FULL))
    run_once(container, log)
    assert log.events == [("warning", "backup_failed", {"reason": "storage_full"})]


def test_an_unexpected_error_does_not_stop_the_service(container: Container) -> None:
    log = FakeLog()
    container.__dict__["daily_backups"] = Failing(RuntimeError("algo inesperado"))
    run_once(container, log)
    assert log.events == [("exception", "backup_error", {})]


def test_start_clears_what_a_cut_left(container: Container) -> None:
    store = container.backup_store
    store.begin(Backup(BackupOrigin.DAILY, NOW).id)
    log = FakeLog()

    start(container, log)

    assert list((container.settings.backup_target_path / "haciendose").iterdir()) == []
    assert log.events == []


class Unreachable:
    def __init__(self, error: Exception) -> None:
        self.error = error

    def discard_unfinished(self) -> None:
        raise self.error


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (
            BackupFailedError(FailureReason.TARGET_UNAVAILABLE),
            ("warning", "backup_cleanup_failed", {"reason": "target_unavailable"}),
        ),
        (RuntimeError("algo inesperado"), ("exception", "backup_cleanup_error", {})),
    ],
)
def test_start_logs_a_cleaning_that_fails(
    container: Container, error: Exception, expected: tuple[str, str, dict[str, Any]]
) -> None:
    container.__dict__["backup_store"] = Unreachable(error)
    log = FakeLog()
    start(container, log)
    assert log.events == [expected]


@pytest.mark.skipif(os.name != "posix", reason="Windows no envia SIGTERM: cierra el proceso")
def test_service_makes_the_daily_and_stops_cleanly(settings: Settings, tmp_path: Path) -> None:
    migrate(settings)
    env = os.environ | {
        "PYTHONPATH": str(SRC),
        "SECRET_KEY": settings.secret_key.get_secret_value(),
        "DATABASE_PATH": str(settings.database_path),
        "STORAGE_ROOT": str(settings.storage_root),
        "BACKUP_TARGET_PATH": str(settings.backup_target_path),
        "BACKUP_HOUR": "0",
        "TZ": "UTC",
        "LOG_LEVEL": "INFO",
    }
    service = subprocess.Popen(
        [sys.executable, "-m", "app.backup_service.main"],
        cwd=tmp_path,
        env=env,
        stdout=subprocess.PIPE,
        text=True,
    )
    assert service.stdout is not None
    assert "backups_started" in service.stdout.readline()
    assert "backup_done" in service.stdout.readline()

    service.send_signal(signal.SIGTERM)
    output, _ = service.communicate(timeout=10)

    assert service.returncode == 0
    assert "backups_stopped" in output
    assert len(list((settings.backup_target_path / "copias").iterdir())) == 1
