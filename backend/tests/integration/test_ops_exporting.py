"""Exportar una copia, con rclone de verdad (AC-006, AC-007, AC-110, OPS-R004, OPS-R005).

Donde rclone no esta instalado, las que lo usan se omiten. En la imagen de `copias` y en la CI,
si esta.
"""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import tarfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from identity_support import FakeClock
from ops_support import FILES, Install, sha
from pydantic import SecretStr

from app.contexts.ops.adapters import exports as exports_adapter
from app.contexts.ops.adapters.exports import LocalExportFolder, RcloneExportPacker
from app.contexts.ops.adapters.state_db import SqliteOpsState
from app.contexts.ops.application.exporting import ExportBackup
from app.contexts.ops.domain.backup import (
    MIN_FREE_BYTES,
    Backup,
    BackupFailedError,
    BackupOrigin,
    FailureReason,
)
from app.contexts.ops.domain.export import export_bytes
from app.contexts.ops.domain.request import BackupRequest, RequestKind
from app.shared.audit import AuditEntry

needs_rclone = pytest.mark.skipif(
    shutil.which("rclone") is None, reason="Falta rclone, que trae la imagen de copias"
)

KEY = "una clave inventada para las pruebas, larga"
OTHER_KEY = "otra clave inventada para las pruebas, larga"
MADRID = ZoneInfo("Europe/Madrid")
DAWN = datetime(2026, 12, 22, 2, 0, tzinfo=UTC)


class RecordedLog:
    def __init__(self) -> None:
        self.entries: list[AuditEntry] = []

    def record(self, entry: AuditEntry) -> None:
        self.entries.append(entry)


@pytest.fixture
def install(tmp_path: Path) -> Install:
    return Install(tmp_path)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def log() -> RecordedLog:
    return RecordedLog()


def exporter(
    install: Install,
    clock: FakeClock,
    log: RecordedLog,
    *,
    key: str = KEY,
    free: int = 10 * MIN_FREE_BYTES,
    program: str = "rclone",
) -> ExportBackup:
    store = install.store(free)
    return ExportBackup(
        store,
        RcloneExportPacker(store, SecretStr(key), MADRID, program),
        LocalExportFolder(install.backups),
        SqliteOpsState(install.backups),
        log,
        clock,
        MADRID,
        has_key=bool(key),
    )


def asked(backup: Backup, clock: FakeClock) -> BackupRequest:
    request = BackupRequest.new(
        RequestKind.EXPORT, clock(), requested_by="ana", backup_id=backup.id
    )
    return request.started(clock())


def decrypt(file: Path, key: str) -> subprocess.CompletedProcess[bytes]:
    """Como cuenta el manual: un remoto `crypt` sobre su carpeta, sin cifrar los nombres."""
    no_config = {"RCLONE_CONFIG": str(file.with_name("sin-configuracion.conf"))}
    obscured = subprocess.run(
        ["rclone", "obscure", "-"],
        input=key.encode(),
        env=os.environ | no_config,
        capture_output=True,
        check=True,
    )
    env = (
        os.environ
        | no_config
        | {
            "RCLONE_CONFIG_ABRIR_TYPE": "crypt",
            "RCLONE_CONFIG_ABRIR_REMOTE": str(file.parent),
            "RCLONE_CONFIG_ABRIR_FILENAME_ENCRYPTION": "off",
            "RCLONE_CONFIG_ABRIR_PASSWORD": obscured.stdout.decode().strip(),
        }
    )
    name = file.name.removesuffix(".bin")
    return subprocess.run(["rclone", "cat", f"abrir:{name}"], env=env, capture_output=True)


def members(tar_bytes: bytes) -> dict[str, bytes]:
    found: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(tar_bytes)) as tar:
        for member in tar:
            content = tar.extractfile(member)
            assert content is not None
            found[member.name] = content.read()
    return found


def exported(install: Install) -> list[Path]:
    return sorted((install.backups / "exportacion").rglob("*.bin"))


@needs_rclone
def test_export_opens_with_rclone_and_the_key(
    install: Install, clock: FakeClock, log: RecordedLog
) -> None:
    """AC-006 y AC-007: un tar con la lista, la base de datos y cada contenido."""
    backup = install.take().run(BackupOrigin.DAILY, DAWN)
    store = install.store()
    manifest = store.manifest(backup.id)

    assert exporter(install, clock, log).run(asked(backup, clock)) == backup

    found = LocalExportFolder(install.backups).current()
    assert found is not None
    assert found.path.name == "open-garage-2026-12-22-0300.tar.bin"
    assert (found.export.backup, found.export.finished_at) == (backup, clock())
    assert found.export.bytes <= export_bytes(manifest)
    opened = decrypt(found.path, KEY)
    assert opened.returncode == 0
    contents = members(opened.stdout)
    assert list(contents)[:2] == ["lista.json", "base.db"]
    assert contents["lista.json"] == store.manifest_file(backup.id).read_bytes()
    assert contents["base.db"] == store.database_of(backup.id).read_bytes()
    stored = {f"ficheros/{each[:2]}/{each[2:4]}/{each}" for each in map(sha, FILES.values())}
    assert set(list(contents)[2:]) == stored
    assert {contents[name] for name in stored} == set(FILES.values())
    assert [(each.action, each.target_id, each.actor_account_id) for each in log.entries] == [
        ("backup.exported", backup.id, "ana")
    ]
    assert install.unfinished() == []


@needs_rclone
def test_without_the_key_nothing_can_be_read(
    install: Install, clock: FakeClock, log: RecordedLog
) -> None:
    """OPS-R005: ni con otra clave, ni mirando el fichero."""
    backup = install.take().run(BackupOrigin.DAILY, DAWN)
    exporter(install, clock, log).run(asked(backup, clock))
    [file] = exported(install)

    assert decrypt(file, OTHER_KEY).returncode != 0
    raw = file.read_bytes()
    assert raw.startswith(b"RCLONE\x00\x00")
    assert not [content for content in FILES.values() if content in raw]
    assert b"lista.json" not in raw


@needs_rclone
def test_only_the_last_export_is_kept_and_for_a_day(
    install: Install, clock: FakeClock, log: RecordedLog
) -> None:
    """AC-110 y OPS-R013."""
    first = install.take().run(BackupOrigin.DAILY, DAWN)
    second = install.take().run(BackupOrigin.MANUAL, clock())
    exports = exporter(install, clock, log)
    folder = LocalExportFolder(install.backups)

    exports.run(asked(first, clock))
    clock.advance(hours=1)
    exports.run(asked(second, clock))
    exports.run(asked(second, clock))

    current = folder.current()
    assert current is not None
    assert current.export.backup == second
    assert exported(install) == [current.path]
    clock.advance(hours=23, minutes=59)
    assert not exports.discard_expired()
    clock.advance(minutes=1)
    assert exports.discard_expired()
    assert folder.current() is None
    assert exported(install) == []
    assert not exports.discard_expired()


@needs_rclone
@pytest.mark.parametrize("problem", ["no_room", "missing_content", "rclone_fails"])
def test_a_failed_export_leaves_the_previous_one(
    install: Install, clock: FakeClock, log: RecordedLog, problem: str
) -> None:
    """OPS-R004 y OPS-R013: no se escribe nada si no cabe, y lo que deja a medias se va."""
    backup = install.take().run(BackupOrigin.DAILY, DAWN)
    exporter(install, clock, log).run(asked(backup, clock))
    before = exported(install)
    exports = exporter(install, clock, log)
    expected: type[Exception] = BackupFailedError
    if problem == "no_room":
        exports = exporter(install, clock, log, free=MIN_FREE_BYTES)
    elif problem == "missing_content":
        install.contents()[0].unlink()
    else:
        exports = exporter(install, clock, log, program="rclone-que-no-hay")
        expected = FileNotFoundError

    with pytest.raises(expected):
        exports.run(asked(backup, clock))

    assert exported(install) == before
    assert [entry.action for entry in log.entries] == ["backup.exported"]
    assert install.unfinished() == []


@pytest.mark.skipif(os.name != "posix", reason="El rclone falso es un guion de sh")
@pytest.mark.parametrize(
    ("message", "expected"),
    [("no space left on device", BackupFailedError), ("otro fallo con datos", RuntimeError)],
    ids=["disk_full", "other"],
)
def test_a_failing_rclone_says_only_why(
    install: Install,
    clock: FakeClock,
    log: RecordedLog,
    tmp_path: Path,
    message: str,
    expected: type[Exception],
) -> None:
    """OPS-R012: el disco lleno es un motivo; otro fallo, sin su texto."""
    fake = tmp_path / "rclone-falso"
    fake.write_text(
        '#!/bin/sh\nif [ "$1" = obscure ]; then echo ofuscada; exit 0; fi\n'
        f'cat > /dev/null\necho "{message}" >&2\nexit 1\n'
    )
    fake.chmod(0o755)
    backup = install.take().run(BackupOrigin.DAILY, DAWN)

    with pytest.raises(expected) as failure:
        exporter(install, clock, log, program=str(fake)).run(asked(backup, clock))

    assert "datos" not in str(failure.value)
    if isinstance(failure.value, BackupFailedError):
        assert failure.value.reason is FailureReason.STORAGE_FULL
    assert exported(install) == []
    assert install.unfinished() == []


def test_without_a_key_nothing_is_exported(install: Install, clock: FakeClock) -> None:
    """AC-208. Ni siquiera se llama a rclone."""
    backup = install.take().run(BackupOrigin.DAILY, DAWN)
    log = RecordedLog()

    with pytest.raises(BackupFailedError) as failure:
        exporter(install, clock, log, key="").run(asked(backup, clock))
    assert failure.value.reason is FailureReason.NO_KEY
    store = install.store()
    packer = RcloneExportPacker(store, None, MADRID, "rclone-que-no-hay")
    with pytest.raises(BackupFailedError) as failure:
        packer.pack(backup, install.backups)
    assert failure.value.reason is FailureReason.NO_KEY
    assert log.entries == []
    assert not (install.backups / "exportacion").exists()


@needs_rclone
def test_the_key_never_goes_on_the_command_line_nor_with_the_env_file(
    install: Install, clock: FakeClock, log: RecordedLog, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SEC-R015: a rclone le llega ofuscada, por su entrada o su entorno, y nada mas de .env."""
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", KEY)
    monkeypatch.setenv("SECRET_KEY", "otra clave inventada del servidor")
    calls: list[dict[str, Any]] = []
    real_popen, real_run = subprocess.Popen, subprocess.run

    def popen(args: list[str], **options: Any) -> Any:
        calls.append({"args": args, "env": options["env"]})
        return real_popen(args, **options)

    def run(args: list[str], **options: Any) -> Any:
        calls.append({"args": args, "env": options["env"], "input": options["input"]})
        return real_run(args, **options)

    monkeypatch.setattr(exports_adapter.subprocess, "Popen", popen)
    monkeypatch.setattr(exports_adapter.subprocess, "run", run)
    backup = install.take().run(BackupOrigin.DAILY, DAWN)

    exporter(install, clock, log).run(asked(backup, clock))

    # `run` tambien pasa por Popen: cada orden puede salir dos veces.
    assert {call["args"][1] for call in calls} == {"obscure", "rcat"}
    assert [call["input"] for call in calls if "input" in call] == [KEY.encode()]
    for call in calls:
        assert not [arg for arg in call["args"] if KEY in arg]
        assert KEY not in call["env"].values()
        assert not {"BACKUP_ENCRYPTION_KEY", "SECRET_KEY"} & set(call["env"])
