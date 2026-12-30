"""Traer una copia del destino, con rclone de verdad haciendo de S3 y de SFTP (TEST-R005).

AC-011 y OPS-R006: se baja solo lo que se pide, y se comprueba. Una traida no se vuelve a subir.
"""

from __future__ import annotations

import hashlib
import io
import subprocess
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr
from remote_support import (
    FOLDER,
    KEY,
    Destination,
    needs_rclone,
    needs_ssh_keygen,
    serving_s3,
    serving_sftp,
)

from app.contexts.ops.adapters import remote as remote_adapter
from app.contexts.ops.adapters.backup_folder import LocalBackupStore, LocalPendingBackup
from app.contexts.ops.adapters.remote import WORKSPACE_NAME, RcloneRemoteBackups
from app.contexts.ops.domain.backup import Backup, BackupFailedError, FailureReason, Manifest

FIRST, FETCHED = "20261226T020000Z-diaria", "20261229T100000Z-drive"
NEW = "20261229T110000Z-drive"
PHOTO, MANUAL = b"una foto del coche", b"el manual del taller"

pytestmark = needs_rclone


def sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def finished(backups: Path, backup_id: str, *contents: bytes) -> Manifest:
    """Una copia como la deja el servidor, con su lista de verdad."""
    pending = LocalBackupStore(backups).begin(backup_id)
    pending.database.write_bytes(f"la base de {backup_id}".encode())
    files = {
        f"documentos/{index}.pdf": pending.add_content(io.BytesIO(content))
        for index, content in enumerate(contents)
    }
    backup = Backup.from_id(backup_id)
    manifest = Manifest(
        backup=backup, app_version="0.1.0", schema_revision="rev1", files=files, bytes=1024
    )
    pending.finish(manifest)
    return manifest


@pytest.fixture
def s3(tmp_path: Path) -> Iterator[Destination]:
    with serving_s3(tmp_path) as found:
        yield found


@pytest.fixture
def sftp(tmp_path: Path) -> Iterator[Destination]:
    with serving_sftp(tmp_path) as found:
        yield found


@pytest.fixture(params=["s3", pytest.param("sftp", marks=needs_ssh_keygen)])
def destination(request: pytest.FixtureRequest) -> Destination:
    found: Destination = request.getfixturevalue(request.param)
    return found


@pytest.fixture
def secrets(tmp_path: Path) -> Path:
    return tmp_path / "secretos"


@pytest.fixture
def there(tmp_path: Path) -> Path:
    """Las copias del servidor de antes: las que se subieron."""
    return tmp_path / "copias-de-antes"


@pytest.fixture
def here(tmp_path: Path) -> Path:
    """Las copias del servidor que las trae."""
    return tmp_path / "copias-de-ahora"


def uploaded(destination: Destination, secrets: Path, there: Path) -> None:
    settings, _place = destination
    RcloneRemoteBackups(secrets, SecretStr(KEY), there).upload(settings, FOLDER)


def fetching(secrets: Path, here: Path) -> tuple[RcloneRemoteBackups, LocalPendingBackup]:
    return RcloneRemoteBackups(secrets, SecretStr(KEY), here), LocalBackupStore(here).begin(NEW)


def failed(action: Any) -> FailureReason:
    with pytest.raises(BackupFailedError) as caught:
        action()
    return caught.value.reason


def test_it_brings_the_database_and_only_the_contents_asked(
    destination: Destination, secrets: Path, there: Path, here: Path
) -> None:
    """AC-011: lo que ya hay en el servidor no se baja. Lo de en medio no se queda."""
    settings, _place = destination
    finished(there, FIRST, PHOTO, MANUAL)
    uploaded(destination, secrets, there)
    remote, pending = fetching(secrets, here)

    remote.fetch(settings, FOLDER, FIRST, [sha(PHOTO)], pending)

    assert pending.database.read_bytes() == f"la base de {FIRST}".encode()
    store = LocalBackupStore(here)
    assert store.missing_files({"foto": sha(PHOTO), "manual": sha(MANUAL)}) == {sha(MANUAL)}
    assert [path.name for path in (here / "haciendose").iterdir()] == [NEW]
    assert not (secrets / WORKSPACE_NAME).exists()


def test_what_is_not_there_is_damaged(
    destination: Destination, secrets: Path, there: Path, here: Path
) -> None:
    """rclone se salta sin avisar lo que no esta."""
    settings, _place = destination
    finished(there, FIRST, PHOTO)
    uploaded(destination, secrets, there)
    remote, pending = fetching(secrets, here)

    reason = failed(lambda: remote.fetch(settings, FOLDER, FIRST, [sha(MANUAL)], pending))

    assert reason is FailureReason.DAMAGED
    assert [path.name for path in (here / "haciendose").iterdir()] == [NEW]


def test_a_content_that_is_not_what_its_name_says_is_damaged(
    destination: Destination, secrets: Path, there: Path, here: Path
) -> None:
    """Cambiado alli de sitio, o por otro."""
    settings, _place = destination
    finished(there, FIRST, PHOTO)
    name = sha(PHOTO)
    (there / "ficheros" / name[:2] / name[2:4] / name).write_bytes(MANUAL)
    uploaded(destination, secrets, there)
    remote, pending = fetching(secrets, here)

    reason = failed(lambda: remote.fetch(settings, FOLDER, FIRST, [name], pending))

    assert reason is FailureReason.DAMAGED


def test_a_fetched_copy_is_not_uploaded_again(
    destination: Destination, secrets: Path, there: Path, here: Path
) -> None:
    """Sus datos ya estan alli, con el nombre que tenian."""
    settings, _place = destination
    finished(there, FIRST, PHOTO)
    finished(there, FETCHED, PHOTO)
    uploaded(destination, secrets, there)
    remote, pending = fetching(secrets, here)

    assert remote.list_backups(settings, FOLDER) == [FIRST]
    assert failed(lambda: remote.fetch(settings, FOLDER, FETCHED, [], pending)) is (
        FailureReason.DAMAGED
    )


def test_a_full_disk_here_is_not_a_full_destination(
    s3: Destination, secrets: Path, here: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Al traer, lo que se llena es el disco del servidor (OPS-R004)."""
    settings, _place = s3
    real_run = subprocess.run

    def run(args: list[str], **options: Any) -> Any:
        if args[1] == "copy":
            return subprocess.CompletedProcess(args, 1, b"", b"write: no space left on device")
        return real_run(args, **options)

    monkeypatch.setattr(remote_adapter.subprocess, "run", run)
    remote, pending = fetching(secrets, here)

    reason = failed(lambda: remote.fetch(settings, FOLDER, FIRST, [], pending))

    assert reason is FailureReason.STORAGE_FULL
    assert [path.name for path in (here / "haciendose").iterdir()] == [NEW]


def test_access_data_the_destination_does_not_take(
    s3: Destination, secrets: Path, here: Path
) -> None:
    """Otro motivo sigue siendo el suyo."""
    settings, _place = s3
    remote, pending = fetching(secrets, here)
    wrong = replace(settings, secret_access_key="otro-secreto")

    reason = failed(lambda: remote.fetch(wrong, FOLDER, FIRST, [], pending))

    assert reason is FailureReason.REMOTE_UNAUTHORIZED
