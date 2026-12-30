"""Traer una copia del destino: el encargo `fetch` en `copias`, y que no se vuelva a subir.

AC-011, OPS-R004, OPS-R006 y OPS-R014, con estado.db, secretos/ y las copias de verdad
(TEST-R004). El destino es uno falso, con las copias de otra instalacion: traer con rclone de
verdad, en test_ops_remote_fetching.py.
"""

from __future__ import annotations

import shutil
from collections.abc import Collection, Sequence
from datetime import UTC, timedelta
from pathlib import Path

import pytest
from identity_support import NOW, FakeClock
from ops_support import Install, sha

from app.contexts.ops.adapters.backup_folder import LocalBackupStore
from app.contexts.ops.adapters.destination_files import LocalDestinationSettings
from app.contexts.ops.adapters.live_data import SqliteLiveDatabase
from app.contexts.ops.adapters.state_db import SqliteOpsState
from app.contexts.ops.application.fetching import FetchBackup
from app.contexts.ops.application.requests import ServeRequests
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
from app.contexts.ops.domain.request import BackupRequest, RequestKind, RequestStatus
from app.contexts.ops.ports.backups import PendingBackup
from app.shared.audit import AuditEntry

KEY = "f" * 64
S3 = S3Settings(
    endpoint="https://s3.example.com",
    region="",
    bucket="copias-del-taller",
    access_key_id="clave-de-prueba",
    secret_access_key="secreto-de-prueba",
)
THEIR_PHOTO = b"la foto que solo tenia el servidor de antes"
LATER = NOW + timedelta(days=10)


class FakeRemote:
    """El destino: las copias de otra instalacion, como quedaron alli. Apunta lo que trae.

    Puede fallar, dar una base de datos que no lo es o saltarse los contenidos, como rclone.
    """

    def __init__(self, there: LocalBackupStore) -> None:
        self._there = there
        self.fetched: list[set[str]] = []
        self.failure: Exception | None = None
        self.database: bytes | None = None
        self.skips_contents = False

    def upload(self, settings: RemoteSettings, folder: str) -> None:
        return None

    def delete(self, settings: RemoteSettings, folder: str, names: Collection[str]) -> None:
        return None

    def list_backups(self, settings: RemoteSettings, folder: str) -> Sequence[str]:
        return [backup.id for backup in reversed(self._there.list())]

    def manifest(self, settings: RemoteSettings, folder: str, backup_id: str) -> Manifest:
        if backup_id not in self.list_backups(settings, folder):
            raise BackupFailedError(FailureReason.REMOTE_NOT_FOUND)
        return self._there.manifest(backup_id)

    def fetch(
        self,
        settings: RemoteSettings,
        folder: str,
        backup_id: str,
        contents: Collection[str],
        into: PendingBackup,
    ) -> None:
        self.fetched.append(set(contents))
        if self.failure is not None:
            raise self.failure
        if self.database is None:
            shutil.copyfile(self._there.database_of(backup_id), into.database)
        else:
            into.database.write_bytes(self.database)
        for sha256 in [] if self.skips_contents else contents:
            with self._there.open_content(sha256) as content:
                into.add_content(content)


class RecordedLog:
    def __init__(self) -> None:
        self.entries: list[AuditEntry] = []

    def record(self, entry: AuditEntry) -> None:
        self.entries.append(entry)


@pytest.fixture
def install(tmp_path: Path) -> Install:
    return Install(tmp_path)


@pytest.fixture
def files(tmp_path: Path) -> LocalDestinationSettings:
    """Un destino ya probado, como lo deja `connect` (OPS-R015)."""
    found = LocalDestinationSettings(tmp_path / "secretos")
    found.save_new(S3)
    found.promote_new()
    return found


@pytest.fixture
def state(install: Install, files: LocalDestinationSettings) -> SqliteOpsState:
    found = SqliteOpsState(install.backups)
    found.save_destination(Destination.connected_to(S3.place, KEY))
    return found


@pytest.fixture
def remote(tmp_path: Path) -> FakeRemote:
    """Una copia del servidor de antes, que usa el manual que tambien hay aqui y su foto."""
    before = tmp_path / "antes"
    before.mkdir()
    old = Install(before)
    old.put("fotos/coche.jpg", THEIR_PHOTO)
    old.take().run(BackupOrigin.DAILY, NOW)
    return FakeRemote(old.store())


@pytest.fixture
def clock() -> FakeClock:
    found = FakeClock()
    found.advance(days=10)
    return found


@pytest.fixture
def log() -> RecordedLog:
    return RecordedLog()


THEIRS = Backup(BackupOrigin.DAILY, NOW).id


def fetching(
    install: Install,
    files: LocalDestinationSettings,
    state: SqliteOpsState,
    remote: FakeRemote,
    clock: FakeClock,
    log: RecordedLog,
    *,
    free: int | None = None,
    key: str | None = KEY,
) -> FetchBackup:
    store = install.store() if free is None else install.store(free)
    database = SqliteLiveDatabase(install.database)
    return FetchBackup(files, remote, store, database, state, log, clock, key_fingerprint=key)


def served(
    state: SqliteOpsState, install: Install, clock: FakeClock, fetch: FetchBackup
) -> BackupRequest:
    store = install.store()
    serve = ServeRequests(state, install.take(store), RotateBackups(store, UTC), clock, fetch=fetch)
    state.enqueue(
        BackupRequest.new(RequestKind.FETCH, clock(), requested_by="cuenta-admin", backup_id=THEIRS)
    )
    finished = serve.run_next()
    assert finished is not None
    return finished


def test_it_brings_a_copy_without_what_is_already_here(
    install: Install,
    files: LocalDestinationSettings,
    state: SqliteOpsState,
    remote: FakeRemote,
    clock: FakeClock,
    log: RecordedLog,
) -> None:
    """AC-011: una copia nueva, traida, con la fecha de hoy. Caduca a los 2 dias."""
    install.take().run(BackupOrigin.DAILY, NOW)

    finished = served(state, install, clock, fetching(install, files, state, remote, clock, log))

    fetched = Backup(BackupOrigin.FROM_DRIVE, LATER)
    assert (finished.status, finished.backup_id) == (RequestStatus.DONE, fetched.id)
    assert remote.fetched == [{sha(THEIR_PHOTO)}]
    store = install.store()
    assert fetched in store.list()
    assert fetched.expires_at == LATER + timedelta(days=2)
    original = remote.manifest(S3, "", THEIRS)
    assert store.manifest(fetched.id).files == original.files
    assert [(each.action, each.target_id, each.actor_account_id) for each in log.entries] == [
        ("backup.fetched", THEIRS, "cuenta-admin")
    ]
    assert install.unfinished() == []


def test_a_copy_that_is_also_here_brings_only_its_database(
    install: Install,
    files: LocalDestinationSettings,
    state: SqliteOpsState,
    remote: FakeRemote,
    clock: FakeClock,
    log: RecordedLog,
) -> None:
    install.put("fotos/coche.jpg", THEIR_PHOTO)
    install.take().run(BackupOrigin.DAILY, NOW)

    finished = served(state, install, clock, fetching(install, files, state, remote, clock, log))

    assert finished.status is RequestStatus.DONE
    assert remote.fetched == [set()]


def test_without_room_nothing_is_brought(
    install: Install,
    files: LocalDestinationSettings,
    state: SqliteOpsState,
    remote: FakeRemote,
    clock: FakeClock,
    log: RecordedLog,
) -> None:
    """AC-216 y OPS-R004: con lo que ocupa la copia entera, lo mas que puede hacer falta."""
    fetch = fetching(install, files, state, remote, clock, log, free=0)

    finished = served(state, install, clock, fetch)

    assert (finished.status, finished.reason) == (RequestStatus.FAILED, FailureReason.STORAGE_FULL)
    assert remote.fetched == []
    assert log.entries == []


@pytest.mark.parametrize("broken", ["database", "contents", "destination"])
def test_what_does_not_arrive_whole_is_not_kept(
    install: Install,
    files: LocalDestinationSettings,
    state: SqliteOpsState,
    remote: FakeRemote,
    clock: FakeClock,
    log: RecordedLog,
    broken: str,
) -> None:
    """AC-216 y OPS-R003: nadie ve una copia a medias. Lo guardado lo quita la rotacion."""
    expected = FailureReason.DAMAGED
    if broken == "database":
        remote.database = b"esto no es una base de datos"
    elif broken == "contents":
        remote.skips_contents = True
    else:
        remote.failure = BackupFailedError(FailureReason.REMOTE_UNREACHABLE)
        expected = FailureReason.REMOTE_UNREACHABLE

    finished = served(state, install, clock, fetching(install, files, state, remote, clock, log))

    assert (finished.status, finished.reason) == (RequestStatus.FAILED, expected)
    assert finished.backup_id == THEIRS
    assert install.store().list() == []
    assert install.unfinished() == []
    assert log.entries == []


def test_a_copy_no_longer_there_is_not_found(
    install: Install,
    files: LocalDestinationSettings,
    state: SqliteOpsState,
    remote: FakeRemote,
    clock: FakeClock,
    log: RecordedLog,
) -> None:
    fetch = fetching(install, files, state, remote, clock, log)
    request = BackupRequest.new(RequestKind.FETCH, clock(), backup_id="20261201T020000Z-diaria")

    with pytest.raises(BackupFailedError) as caught:
        fetch.run(request)
    assert caught.value.reason is FailureReason.REMOTE_NOT_FOUND


def test_it_needs_the_key_and_the_destination(
    install: Install,
    files: LocalDestinationSettings,
    state: SqliteOpsState,
    remote: FakeRemote,
    clock: FakeClock,
    log: RecordedLog,
) -> None:
    request = BackupRequest.new(RequestKind.FETCH, clock(), backup_id=THEIRS)
    keyless = fetching(install, files, state, remote, clock, log, key=None)
    with pytest.raises(BackupFailedError) as caught:
        keyless.run(request)
    assert caught.value.reason is FailureReason.NO_KEY

    files.remove()
    with pytest.raises(BackupFailedError) as caught:
        fetching(install, files, state, remote, clock, log).run(request)
    assert caught.value.reason is FailureReason.NOT_CONNECTED

    with pytest.raises(BackupFailedError) as caught:
        fetching(install, files, state, remote, clock, log).run(
            BackupRequest.new(RequestKind.FETCH, clock())
        )
    assert caught.value.reason is FailureReason.UNEXPECTED_ERROR
    assert remote.fetched == []


def test_a_fetched_copy_does_not_make_an_upload_due(
    install: Install,
    files: LocalDestinationSettings,
    state: SqliteOpsState,
    remote: FakeRemote,
    clock: FakeClock,
    log: RecordedLog,
) -> None:
    """Sus datos ya estan alli, con el nombre que tenian: no se vuelve a subir."""
    install.take().run(BackupOrigin.DAILY, NOW)
    state.record_upload(S3.place, KEY, NOW + timedelta(hours=1))
    served(state, install, clock, fetching(install, files, state, remote, clock, log))
    uploading = UploadBackups(files, remote, install.store(), state, clock, key_fingerprint=KEY)

    assert uploading.queue_if_due(clock()) is None

    install.take().run(BackupOrigin.MANUAL, clock())
    assert uploading.queue_if_due(clock()) is not None
