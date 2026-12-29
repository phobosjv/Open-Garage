"""El servicio `copias`: hace la diaria, no se cae y se detiene limpiamente (ADR-0024)."""

from __future__ import annotations

import io
import os
import signal
import subprocess
import sys
from collections.abc import Callable, Collection, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from pydantic import SecretStr

from app.backup_service.main import check_key, run_once, start
from app.config import Settings
from app.container import Container
from app.contexts.ops.adapters.exports import LocalExportFolder
from app.contexts.ops.adapters.live_data import LocalStoredFiles
from app.contexts.ops.adapters.restoration_log import SqlInstallLog
from app.contexts.ops.domain.backup import Backup, BackupFailedError, BackupOrigin, FailureReason
from app.contexts.ops.domain.destination import Destination, RemoteSettings, S3Settings, key_folder
from app.contexts.ops.domain.request import BackupRequest, RequestKind
from app.platform.migrations import migrate
from app.shared.audit import AuditEntry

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

    def error(self, event: str, **values: Any) -> None:
        self.events.append(("error", event, values))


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


def test_start_removes_what_a_cut_upload_left(container: Container) -> None:
    """Una subida cortada, y el fichero de un encargo de importar cortado: nadie los importa."""
    inbox = container.settings.backup_target_path / "entrada"
    inbox.mkdir(parents=True)
    (inbox / "cortada.parcial").write_bytes(b"una subida cortada")
    (inbox / "importacion.tar.bin").write_bytes(b"RCLONE\x00\x00 inventado")
    running = BackupRequest.new(RequestKind.IMPORT, NOW, requested_by="ana").started(NOW)
    container.ops_state.save(running)
    log = FakeLog()

    start(container, log)

    assert list(inbox.iterdir()) == []
    assert log.events == [("warning", "request_interrupted", {"kind": "import"})]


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


# --- Un corte durante una restauracion (AC-108)


class PowerCut(BaseException):
    """Como irse la luz: ningun `except Exception` lo para, y nada se recoge."""


def cut_once(original: Callable[..., Any], *, after: bool = False) -> Callable[..., Any]:
    """Se va la luz en la primera llamada: antes de hacerla o, con `after`, al terminarla."""
    calls: list[object] = []

    def cut(*args: Any) -> Any:
        calls.append(args)
        if len(calls) > 1:
            return original(*args)
        if after:
            original(*args)
        raise PowerCut

    return cut


def cut_restoring(container: Container, backup: Backup) -> None:
    request = BackupRequest.new(RequestKind.RESTORE, NOW, backup_id=backup.id)
    assert container.ops_state.enqueue_alone(request)
    with pytest.raises(PowerCut):
        container.serve_requests.run_next()
    assert container.maintenance.is_on()


def note(container: Container, action: str) -> None:
    """Algo que se hace en la base principal, para saber de cuando son sus datos."""
    SqlInstallLog(container.session_factory).record(AuditEntry(action, "x", None, None, NOW))


def noted(container: Container) -> list[str]:
    with container.session_factory() as session:
        return list(session.scalars(sa.text("SELECT action FROM audit_log ORDER BY rowid")))


def stored(container: Container) -> list[str]:
    root = container.settings.storage_root
    return sorted(path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file())


def test_a_cut_before_replacing_the_database_is_undone(
    container: Container, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Siguen los datos de antes, sin lo anadido ni lo que quedo a medias."""
    for name in ("ab/uno.pdf", "cd/dos.pdf"):
        container.file_store.write(name, io.BytesIO(name.encode()))
    backup = container.take_backup.run(BackupOrigin.DAILY, NOW)
    for name in ("ab/uno.pdf", "cd/dos.pdf"):
        container.file_store.delete(name)
    note(container, "hoy")
    monkeypatch.setattr(LocalStoredFiles, "put", cut_once(LocalStoredFiles.put, after=True))
    cut_restoring(container, backup)
    (container.settings.storage_root / "cd" / "dos.pdf.restaurando").write_bytes(b"a medias")
    log = FakeLog()

    start(container, log)

    assert log.events == [
        ("warning", "request_failed", {"kind": "restore", "reason": "interrupted"})
    ]
    assert stored(container) == []
    assert noted(container) == ["hoy"]
    assert not container.maintenance.is_on()


def test_a_cut_after_replacing_the_database_is_finished(
    container: Container, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Aunque la copia sea de las que sobran: se rota despues de terminarla."""
    backup = container.take_backup.run(BackupOrigin.DAILY, NOW - timedelta(days=20))
    for days in range(7, 0, -1):
        container.take_backup.run(BackupOrigin.DAILY, NOW - timedelta(days=days))
    note(container, "hoy")
    live = container.live_database
    monkeypatch.setattr(live, "upgrade", cut_once(live.upgrade))
    cut_restoring(container, backup)
    log = FakeLog()

    start(container, log)

    assert log.events == [("info", "request_done", {"kind": "restore", "backup": backup.id})]
    assert noted(container) == ["backup.restored"]
    assert backup not in container.backup_store.list()
    assert not container.maintenance.is_on()


def test_a_cut_before_the_previous_backup_only_lifts_maintenance(
    container: Container, monkeypatch: pytest.MonkeyPatch
) -> None:
    backup = container.take_backup.run(BackupOrigin.DAILY, NOW)
    note(container, "hoy")
    take = container.take_backup
    monkeypatch.setattr(take, "run", cut_once(take.run))
    cut_restoring(container, backup)
    log = FakeLog()

    start(container, log)

    assert log.events == [
        ("warning", "request_failed", {"kind": "restore", "reason": "interrupted"})
    ]
    assert noted(container) == ["hoy"]
    assert not container.maintenance.is_on()


def test_a_restoration_that_had_finished_is_not_repeated(
    container: Container, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Se corta despues de quitar el mantenimiento: la web pudo cambiar algo ya."""
    backup = container.take_backup.run(BackupOrigin.DAILY, NOW)
    note(container, "hoy")
    flag = container.maintenance
    monkeypatch.setattr(flag, "turn_off", cut_once(flag.turn_off, after=True))
    request = BackupRequest.new(RequestKind.RESTORE, NOW, backup_id=backup.id)
    assert container.ops_state.enqueue_alone(request)
    with pytest.raises(PowerCut):
        container.serve_requests.run_next()
    note(container, "despues")
    log = FakeLog()

    start(container, log)

    assert log.events == [
        ("warning", "request_failed", {"kind": "restore", "reason": "interrupted"})
    ]
    assert noted(container) == ["backup.restored", "despues"]


def test_maintenance_left_on_without_a_restoration_is_said(container: Container) -> None:
    """Solo pasa si no se pudo volver a la copia previa: lo quita quien administra."""
    container.maintenance.turn_on()
    log = FakeLog()

    start(container, log)

    assert log.events == [("error", "maintenance_left_on", {})]
    assert container.maintenance.is_on()


def test_an_expired_export_is_removed(container: Container) -> None:
    """OPS-R013: a las 24 horas, aunque nadie la pida."""
    folder = LocalExportFolder(container.settings.backup_target_path)
    with folder.workspace() as workspace:
        file = workspace / "open-garage-2026-12-25-0900.tar.bin"
        file.write_bytes(b"RCLONE\x00\x00 inventado")
        backup = Backup(BackupOrigin.DAILY, NOW - timedelta(days=1))
        folder.keep(file, backup, NOW - timedelta(hours=24))
    log = FakeLog()

    run_once(container, log)

    assert ("info", "export_expired", {}) in log.events
    assert folder.current() is None


@pytest.mark.parametrize(
    ("key", "stops"),
    [("una clave corta", True), ("", False), (None, False), ("x" * 32, False)],
    ids=["short", "empty", "missing", "enough"],
)
def test_a_short_key_stops_the_service(settings: Settings, key: str | None, stops: bool) -> None:
    """Un descuido al instalar. Sin clave, la copia del servidor se hace igual (OPS-R005)."""
    secret = None if key is None else SecretStr(key)
    configured = settings.model_copy(update={"backup_encryption_key": secret})
    if not stops:
        check_key(configured)
        return
    with pytest.raises(SystemExit, match="BACKUP_ENCRYPTION_KEY: debe tener al menos 32") as stop:
        check_key(configured)
    assert "corta" not in str(stop.value)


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


class RecordingRemote:
    """El destino, falso: apunta a que carpeta se sube."""

    def __init__(self) -> None:
        self.uploads: list[str] = []

    def upload(self, settings: RemoteSettings, folder: str) -> None:
        self.uploads.append(folder)

    def delete(self, settings: RemoteSettings, folder: str, names: Collection[str]) -> None:
        return None

    def list_backups(self, settings: RemoteSettings, folder: str) -> Sequence[str]:
        return []


def test_a_new_daily_goes_up_in_the_same_round(settings: Settings) -> None:
    """AC-010: con destino y clave, la diaria sube sola, en la misma vuelta."""
    migrate(settings)
    key = SecretStr("una clave inventada para las pruebas, larga")
    update = {"backup_hour": 0, "backup_encryption_key": key}
    container = Container(settings.model_copy(update=update), clock=lambda: NOW)
    remote = RecordingRemote()
    container.__dict__["remote_backups"] = remote
    bucket = S3Settings(
        endpoint="https://s3.example.com",
        region="",
        bucket="copias-del-taller",
        access_key_id="clave-de-prueba",
        secret_access_key="secreto-de-prueba",
    )
    container.destination_settings.save_new(bucket)
    container.destination_settings.promote_new()
    fingerprint = container.backup_key_fingerprint
    assert fingerprint is not None
    container.ops_state.save_destination(Destination.connected_to(bucket.place, fingerprint))
    log = FakeLog()

    run_once(container, log)
    run_once(container, log)

    (daily,) = container.backup_store.list()
    assert remote.uploads == [key_folder(fingerprint)]
    assert container.ops_state.destination().last_upload_at == NOW
    assert log.events == [
        ("info", "backup_done", {"backup": daily.id}),
        ("info", "request_done", {"kind": "upload", "backup": None}),
    ]
