"""Las copias que estan en el destino y no en el servidor: al subir no se rompen.

Asi queda una traida que caduca sin restaurarla, y las de antes tras perder el disco. AC-015 y
OPS-R006, con estado.db, secretos/ y las copias de verdad (TEST-R004). El destino es uno falso:
leer la lista de una copia con rclone de verdad, en test_ops_remote_backups.py.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from datetime import UTC, timedelta
from pathlib import Path

import pytest
from identity_support import NOW, FakeClock
from ops_support import FILES, Install, sha

from app.contexts.ops.adapters.destination_files import LocalDestinationSettings
from app.contexts.ops.adapters.state_db import SqliteOpsState
from app.contexts.ops.application.rotation import RotateBackups
from app.contexts.ops.application.uploading import UploadBackups
from app.contexts.ops.domain.backup import (
    Backup,
    BackupFailedError,
    BackupOrigin,
    FailureReason,
    Manifest,
)
from app.contexts.ops.domain.destination import Destination, RemoteSettings, S3Settings

KEY = "f" * 64
S3 = S3Settings(
    endpoint="https://s3.example.com",
    region="",
    bucket="copias-del-taller",
    access_key_id="clave-de-prueba",
    secret_access_key="secreto-de-prueba",
)
# Solo estan alli.
THERE, ALSO_THERE = "20261201T020000Z-diaria", "20261202T020000Z-diaria"
GONE_COPY = "20261203T020000Z-manual"
USED_THERE, UNUSED = sha(b"lo usa una copia de alli"), sha(b"ya no lo usa nadie")


def listing(backup_id: str, *contents: str) -> Manifest:
    """La lista de una copia de alli, con esos contenidos."""
    return Manifest(
        backup=Backup.from_id(backup_id),
        app_version="0.1.0",
        schema_revision="rev1",
        files={f"documentos/{index}.pdf": sha256 for index, sha256 in enumerate(contents)},
        bytes=1024,
    )


class FakeRemote:
    """Lo que hay alli y la lista de cada copia, o el fallo al leerla. Apunta lo que lee y lo que
    borra."""

    def __init__(
        self,
        there: Sequence[str] = (),
        lists: Mapping[str, Manifest | BackupFailedError] | None = None,
    ) -> None:
        self.there = list(there)
        self.lists = dict(lists or {})
        self.read: list[str] = []
        self.deletions: list[list[str]] = []

    def upload(self, settings: RemoteSettings, folder: str) -> None:
        return None

    def delete(self, settings: RemoteSettings, folder: str, names: Collection[str]) -> None:
        self.deletions.append(list(names))

    def list_backups(self, settings: RemoteSettings, folder: str) -> Sequence[str]:
        return self.there

    def manifest(self, settings: RemoteSettings, folder: str, backup_id: str) -> Manifest:
        self.read.append(backup_id)
        found = self.lists[backup_id]
        if isinstance(found, BackupFailedError):
            raise found
        return found


@pytest.fixture
def install(tmp_path: Path) -> Install:
    return Install(tmp_path)


@pytest.fixture
def state(install: Install, tmp_path: Path) -> SqliteOpsState:
    """Con un destino ya probado, como lo deja `connect` (OPS-R015)."""
    files = LocalDestinationSettings(tmp_path / "secretos")
    files.save_new(S3)
    files.promote_new()
    state = SqliteOpsState(install.backups)
    state.save_destination(Destination.connected_to(S3.place, KEY))
    return state


def upload(install: Install, state: SqliteOpsState, remote: FakeRemote) -> None:
    files = LocalDestinationSettings(install.backups.parent / "secretos")
    store = install.store()
    UploadBackups(files, remote, store, state, FakeClock(), key_fingerprint=KEY).run()


def test_what_rotated_here_and_a_copy_only_there_uses_stays_there(
    install: Install, state: SqliteOpsState
) -> None:
    """AC-015: la copia de alli sigue entera. Ya no se apunta: alli no se borra nunca esa copia."""
    store = install.store()
    old = install.take(store).run(BackupOrigin.BEFORE_RESTORE, NOW - timedelta(days=15))
    install.put("fotos/coche.jpg", b"otra foto")
    install.take(store).run(BackupOrigin.DAILY, NOW)
    RotateBackups(store, UTC, state).run(NOW)
    photo = sha(FILES["fotos/coche.jpg"])
    assert state.remote_deletions() == sorted([old.id, photo])
    remote = FakeRemote([THERE, old.id], {THERE: listing(THERE, photo)})

    upload(install, state, remote)

    assert remote.deletions == [[old.id]]
    assert state.remote_deletions() == []
    assert state.remote_backups() == [THERE]


def test_only_the_lists_of_the_copies_only_there_are_read(
    install: Install, state: SqliteOpsState
) -> None:
    """Una copia que tambien esta aqui ya la guarda la rotacion de aqui, y la que se borra ya no
    usa nada."""
    here = install.take().run(BackupOrigin.DAILY, NOW)
    state.add_remote_deletions([GONE_COPY, USED_THERE, UNUSED])
    remote = FakeRemote(
        [here.id, GONE_COPY, ALSO_THERE, THERE],
        {ALSO_THERE: listing(ALSO_THERE), THERE: listing(THERE, USED_THERE)},
    )

    upload(install, state, remote)

    assert remote.read == [ALSO_THERE, THERE]
    assert [set(names) for names in remote.deletions] == [{GONE_COPY, UNUSED}]
    assert state.remote_deletions() == []
    assert state.remote_backups() == [here.id, ALSO_THERE, THERE]


def test_without_contents_to_delete_no_list_is_read(
    install: Install, state: SqliteOpsState
) -> None:
    """Lo normal: alli solo hay lo que hay aqui. Leer cada lista seria una vuelta por copia."""
    install.take().run(BackupOrigin.DAILY, NOW)
    state.add_remote_deletions([GONE_COPY])
    remote = FakeRemote([THERE, GONE_COPY], {THERE: listing(THERE)})

    upload(install, state, remote)

    assert remote.read == []
    assert remote.deletions == [[GONE_COPY]]
    assert state.remote_backups() == [THERE]


@pytest.mark.parametrize("reason", [FailureReason.DAMAGED, FailureReason.REMOTE_NOT_FOUND])
def test_if_a_list_there_cannot_be_read_no_content_goes_this_time(
    install: Install, state: SqliteOpsState, reason: FailureReason
) -> None:
    """No se sabe que usa. Las copias si se borran, y la subida ha ido bien."""
    install.take().run(BackupOrigin.DAILY, NOW)
    state.add_remote_deletions([GONE_COPY, USED_THERE, UNUSED])
    remote = FakeRemote([THERE], {THERE: BackupFailedError(reason)})

    upload(install, state, remote)

    assert remote.deletions == [[GONE_COPY]]
    assert state.remote_deletions() == sorted([USED_THERE, UNUSED])
    assert state.destination().last_upload_at is not None

    remote.lists[THERE] = listing(THERE, USED_THERE)
    upload(install, state, remote)

    assert remote.deletions[-1] == [UNUSED]
    assert state.remote_deletions() == []


def test_if_the_destination_fails_while_reading_nothing_is_deleted(
    install: Install, state: SqliteOpsState
) -> None:
    """AC-213: una subida fallida. Lo apuntado sigue para la siguiente."""
    install.take().run(BackupOrigin.DAILY, NOW)
    state.add_remote_deletions([GONE_COPY, UNUSED])
    failure = BackupFailedError(FailureReason.REMOTE_UNREACHABLE)
    remote = FakeRemote([THERE], {THERE: failure})

    with pytest.raises(BackupFailedError):
        upload(install, state, remote)

    assert remote.deletions == []
    assert state.remote_deletions() == sorted([GONE_COPY, UNUSED])
    assert state.destination().last_failure_reason is FailureReason.REMOTE_UNREACHABLE
