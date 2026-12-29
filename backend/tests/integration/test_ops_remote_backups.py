"""Subir y borrar copias en el destino, con rclone de verdad haciendo de S3 y de SFTP (TEST-R005).

AC-010, AC-112, AC-304, OPS-R005 y OPS-R006. Lo que queda alli se abre como lo abriria cualquiera
con rclone y la clave, sin la aplicacion.
"""

from __future__ import annotations

import hashlib
import io
import os
import shutil
import subprocess
from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from pydantic import SecretStr
from remote_support import (
    ACCESS_KEY,
    FOLDER,
    KEY,
    SECRET,
    Destination,
    needs_rclone,
    needs_ssh_keygen,
    serving_s3,
    serving_sftp,
)

from app.contexts.ops.adapters import remote as remote_adapter
from app.contexts.ops.adapters.backup_folder import LocalBackupStore
from app.contexts.ops.adapters.remote import WORKSPACE_NAME, RcloneRemoteBackups
from app.contexts.ops.domain.backup import Backup, BackupFailedError, FailureReason, Manifest
from app.contexts.ops.domain.destination import RemoteSettings, S3Settings

FIRST, SECOND = "20261226T020000Z-diaria", "20261227T020000Z-manual"
PHOTO, MANUAL = b"una foto del coche", b"el manual del taller"

Run = Callable[..., Any]
Opened = dict[str, bytes]


def sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def content_path(content: bytes) -> str:
    name = sha(content)
    return f"ficheros/{name[:2]}/{name[2:4]}/{name}"


def copy_paths(backup_id: str) -> dict[str, bytes]:
    return {
        f"copias/{backup_id}/base.db": f"la base de {backup_id}".encode(),
        f"copias/{backup_id}/lista.json": f"la lista de {backup_id}".encode(),
    }


def keep(backups: Path, backup_id: str, *contents: bytes) -> Opened:
    """Una copia en la carpeta del servidor, con sus contenidos. Devuelve lo que se ha puesto."""
    added = {**copy_paths(backup_id), **{content_path(each): each for each in contents}}
    for relative, data in added.items():
        path = backups / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return added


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
def backups(tmp_path: Path) -> Path:
    return tmp_path / "copias-del-servidor"


@pytest.fixture
def remote(secrets: Path, backups: Path) -> RcloneRemoteBackups:
    return RcloneRemoteBackups(secrets, SecretStr(KEY), backups)


def opened(place: Path, scratch: Path, run: Run = subprocess.run) -> Opened:
    """Lo que hay en la carpeta de la clave, abierto con un `crypt` de rclone y la clave."""
    folder = place / FOLDER
    if not folder.exists():
        return {}
    password = run(["rclone", "obscure", "-"], input=KEY.encode(), capture_output=True, check=True)
    environment = {
        **os.environ,
        "RCLONE_CONFIG": str(scratch / "sin-configuracion.conf"),
        "RCLONE_CONFIG_ABIERTO_TYPE": "crypt",
        "RCLONE_CONFIG_ABIERTO_REMOTE": f"{folder.as_posix()}/",
        "RCLONE_CONFIG_ABIERTO_FILENAME_ENCRYPTION": "standard",
        "RCLONE_CONFIG_ABIERTO_DIRECTORY_NAME_ENCRYPTION": "true",
        "RCLONE_CONFIG_ABIERTO_PASSWORD": password.stdout.decode().strip(),
    }
    target = scratch / f"abierto-{uuid4().hex}"
    run(["rclone", "copy", "abierto:", str(target)], env=environment, check=True)
    files = sorted(path for path in target.rglob("*") if path.is_file())
    return {path.relative_to(target).as_posix(): path.read_bytes() for path in files}


def failed(action: Callable[[], None]) -> FailureReason:
    with pytest.raises(BackupFailedError) as caught:
        action()
    return caught.value.reason


pytestmark = needs_rclone


def test_it_uploads_the_server_folders_encrypted(
    destination: Destination, remote: RcloneRemoteBackups, backups: Path, tmp_path: Path
) -> None:
    """AC-010 y AC-304: alli estan las copias y sus contenidos, y sin la clave no se lee nada.

    Lo demas de esa carpeta no sale: los encargos, lo que esta a medias, la exportacion.
    """
    settings, place = destination
    expected = {**keep(backups, FIRST, PHOTO, MANUAL), **keep(backups, SECOND, MANUAL)}
    for other in ("estado.db", "haciendose/x/base.db", "exportacion/x/copia.tar.bin"):
        (backups / other).parent.mkdir(parents=True, exist_ok=True)
        (backups / other).write_bytes(b"no sale")

    remote.upload(settings, FOLDER)

    assert opened(place, tmp_path) == expected
    raw = [path for path in (place / FOLDER).rglob("*") if path.is_file()]
    assert len(raw) == len(expected)
    for path in raw:
        written = path.relative_to(place).as_posix()
        assert all(word not in written for word in ("copias", "ficheros", "diaria", sha(PHOTO)))
        assert all(data not in path.read_bytes() for data in (PHOTO, MANUAL, b"la base"))


def test_what_is_already_there_is_not_sent_again(
    s3: Destination, remote: RcloneRemoteBackups, backups: Path, tmp_path: Path
) -> None:
    """AC-010: una copia, o un contenido, no cambian. Solo sube lo nuevo."""
    settings, place = s3
    keep(backups, FIRST, PHOTO)
    remote.upload(settings, FOLDER)
    sent = {path: path.stat().st_mtime_ns for path in place.rglob("*") if path.is_file()}

    expected = {**keep(backups, FIRST, PHOTO), **keep(backups, SECOND, PHOTO, MANUAL)}
    remote.upload(settings, FOLDER)

    assert opened(place, tmp_path) == expected
    assert {path: path.stat().st_mtime_ns for path in sent} == sent


def test_a_copy_is_complete_there_once_its_listing_arrives(
    s3: Destination,
    remote: RcloneRemoteBackups,
    backups: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Primero los contenidos, luego cada base.db y al final cada lista: si se corta, ninguna
    copia con lista le falta nada."""
    settings, place = s3
    keep(backups, FIRST, PHOTO)
    seen: list[list[str]] = []
    real = subprocess.run

    def run(args: list[str], **options: Any) -> Any:
        result = real(args, **options)
        if args[1] == "copy":
            seen.append(sorted(opened(place, tmp_path, real)))
        return result

    monkeypatch.setattr(remote_adapter.subprocess, "run", run)
    remote.upload(settings, FOLDER)

    base, listing = sorted(copy_paths(FIRST))
    assert seen == [
        [content_path(PHOTO)],
        [base, content_path(PHOTO)],
        [base, listing, content_path(PHOTO)],
    ]


def test_an_empty_server_folder_takes_nothing_away(
    destination: Destination, remote: RcloneRemoteBackups, backups: Path, tmp_path: Path
) -> None:
    """AC-112 y OPS-R006: subir nunca iguala las carpetas. Un disco que no se monto no borra
    nada alli."""
    settings, place = destination
    expected = keep(backups, FIRST, PHOTO)
    remote.upload(settings, FOLDER)

    for name in ("copias", "ficheros"):
        shutil.rmtree(backups / name)
    remote.upload(settings, FOLDER)

    assert opened(place, tmp_path) == expected


def test_it_deletes_only_the_names_it_is_given(
    destination: Destination,
    remote: RcloneRemoteBackups,
    backups: Path,
    secrets: Path,
    tmp_path: Path,
) -> None:
    """AC-112: lo que roto, por su nombre exacto. Los que no estan alli no fallan."""
    settings, place = destination
    keep(backups, FIRST, PHOTO, MANUAL)
    second = keep(backups, SECOND, MANUAL)
    remote.upload(settings, FOLDER)

    gone = [FIRST, sha(PHOTO), "20991231T000000Z-diaria", sha(b"nunca subido"), "no-es-nada"]
    remote.delete(settings, FOLDER, gone)

    assert opened(place, tmp_path) == second
    assert not (secrets / WORKSPACE_NAME).exists()
    # En SFTP no queda la carpeta vacia de la copia borrada: alli, copias/<id>/.
    second_level = [path for path in (place / FOLDER).glob("*/*") if path.is_dir()]
    assert all(any(path.iterdir()) for path in second_level)


def test_with_nothing_to_delete_rclone_is_not_called(
    s3: Destination, remote: RcloneRemoteBackups, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings, _place = s3

    def run(args: list[str], **options: Any) -> Any:
        raise AssertionError("no debia llamar a rclone")

    monkeypatch.setattr(remote_adapter.subprocess, "run", run)
    remote.delete(settings, FOLDER, [])
    remote.delete(settings, FOLDER, ["no-es-nada", "../copias"])


def test_access_data_the_destination_does_not_take(
    destination: Destination, remote: RcloneRemoteBackups, backups: Path
) -> None:
    """AC-212: la subida falla con su motivo, sin lo que dijo el destino."""
    settings, _place = destination
    keep(backups, FIRST, PHOTO)
    if isinstance(settings, S3Settings):
        wrong: RemoteSettings = replace(settings, secret_access_key="otro-secreto")
    else:
        wrong = replace(settings, password="otra contraseña")

    assert failed(lambda: remote.upload(wrong, FOLDER)) is FailureReason.REMOTE_UNAUTHORIZED
    assert failed(lambda: remote.delete(wrong, FOLDER, [FIRST])) is (
        FailureReason.REMOTE_UNAUTHORIZED
    )


def test_without_the_key_nothing_leaves(secrets: Path, backups: Path) -> None:
    """OPS-R005: lo que sale del servidor va cifrado."""
    keep(backups, FIRST, PHOTO)
    remote = RcloneRemoteBackups(secrets, None, backups)
    settings = S3Settings(
        endpoint="https://s3.example.com",
        region="",
        bucket="cubo",
        access_key_id=ACCESS_KEY,
        secret_access_key=SECRET,
    )

    assert failed(lambda: remote.upload(settings, FOLDER)) is FailureReason.NO_KEY
    assert failed(lambda: remote.delete(settings, FOLDER, [FIRST])) is FailureReason.NO_KEY


def test_it_lists_only_the_copies_that_are_whole_there(
    destination: Destination, remote: RcloneRemoteBackups, backups: Path, secrets: Path
) -> None:
    """AC-014: las que tienen su lista, la mas reciente primero. Una a medias, o una carpeta con
    otro nombre, no son copias."""
    settings, _place = destination
    keep(backups, FIRST, PHOTO)
    keep(backups, SECOND, MANUAL)
    keep(backups, "20261228T020000Z-diaria")
    (backups / "copias" / "20261228T020000Z-diaria" / "lista.json").unlink()
    keep(backups, "no-es-una-copia")
    remote.upload(settings, FOLDER)

    assert remote.list_backups(settings, FOLDER) == [SECOND, FIRST]
    assert not (secrets / WORKSPACE_NAME).exists()


def test_with_nothing_there_there_are_no_copies(
    destination: Destination, remote: RcloneRemoteBackups
) -> None:
    """Un destino recien conectado: alli aun no esta ni la carpeta de la clave."""
    settings, _place = destination
    assert remote.list_backups(settings, FOLDER) == []


def test_looking_with_access_data_the_destination_does_not_take(
    destination: Destination, remote: RcloneRemoteBackups
) -> None:
    settings, _place = destination
    if isinstance(settings, S3Settings):
        wrong: RemoteSettings = replace(settings, secret_access_key="otro-secreto")
    else:
        wrong = replace(settings, password="otra contraseña")

    with pytest.raises(BackupFailedError) as caught:
        remote.list_backups(wrong, FOLDER)
    assert caught.value.reason is FailureReason.REMOTE_UNAUTHORIZED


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


def test_it_reads_the_list_of_a_copy_there(
    destination: Destination, remote: RcloneRemoteBackups, backups: Path, secrets: Path
) -> None:
    """AC-015: lo que usa una copia que solo esta alli."""
    settings, _place = destination
    first = finished(backups, FIRST, PHOTO, MANUAL)
    finished(backups, SECOND, MANUAL)
    remote.upload(settings, FOLDER)

    assert remote.manifest(settings, FOLDER, FIRST) == first
    assert not (secrets / WORKSPACE_NAME).exists()


def test_the_list_of_a_copy_that_is_not_there_is_not_found(
    destination: Destination, remote: RcloneRemoteBackups, backups: Path
) -> None:
    """Ni la carpeta de la clave, o la carpeta sin esa copia."""
    settings, _place = destination
    assert (
        failed(lambda: remote.manifest(settings, FOLDER, FIRST)) is FailureReason.REMOTE_NOT_FOUND
    )

    finished(backups, FIRST, PHOTO)
    remote.upload(settings, FOLDER)

    assert (
        failed(lambda: remote.manifest(settings, FOLDER, SECOND)) is FailureReason.REMOTE_NOT_FOUND
    )


def test_a_list_that_is_not_understood_or_is_another_one_is_damaged(
    destination: Destination, remote: RcloneRemoteBackups, backups: Path
) -> None:
    settings, _place = destination
    finished(backups, FIRST, PHOTO)
    keep(backups, SECOND)
    other = "20261228T020000Z-diaria"
    keep(backups, other)
    shutil.copyfile(
        backups / "copias" / FIRST / "lista.json", backups / "copias" / other / "lista.json"
    )
    remote.upload(settings, FOLDER)

    assert failed(lambda: remote.manifest(settings, FOLDER, SECOND)) is FailureReason.DAMAGED
    assert failed(lambda: remote.manifest(settings, FOLDER, other)) is FailureReason.DAMAGED
