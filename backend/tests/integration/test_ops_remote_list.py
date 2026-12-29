"""Lo que hay en el destino: se mira al conectar y tras cada subida, y lo ve el panel.

AC-014, AC-111 y OPS-R011, con estado.db, secretos/ y las copias de verdad (TEST-R004). El destino
es uno falso: listar con rclone de verdad, en test_ops_remote_backups.py.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Collection, Sequence
from contextlib import closing
from dataclasses import replace
from datetime import UTC
from pathlib import Path

import pytest
from identity_support import NOW, FakeClock
from ops_support import Install

from app.contexts.ops.adapters.destination_files import LocalDestinationSettings
from app.contexts.ops.adapters.state_db import STATE_NAME, SqliteOpsState
from app.contexts.ops.application.destinations import ConnectDestination
from app.contexts.ops.application.panel import BackupPanel
from app.contexts.ops.application.uploading import UploadBackups
from app.contexts.ops.domain.backup import BackupFailedError, BackupOrigin, FailureReason, Manifest
from app.contexts.ops.domain.destination import (
    Destination,
    DestinationKind,
    RemotePlace,
    RemoteSettings,
    S3Settings,
    key_folder,
)
from app.contexts.ops.domain.request import BackupRequest, RequestKind
from app.contexts.ops.domain.schedule import DailySchedule
from app.shared.audit import AuditEntry
from app.shared.pagination import Page
from app.shared.principal import Principal, Role

OLD_KEY, KEY = "e" * 64, "f" * 64
OLDEST, OLDER = "20261201T020000Z-diaria", "20261215T020000Z-manual"
S3 = S3Settings(
    endpoint="https://s3.example.com",
    region="",
    bucket="copias-del-taller",
    access_key_id="clave-de-prueba",
    secret_access_key="secreto-de-prueba",
)
OTHER = RemotePlace(DestinationKind.SFTP, "copias.example.net", "")
ADMIN = Principal(account_id="cuenta-admin", workshop_id="taller", role=Role.ADMIN)


class FakeRemote:
    """Prueba, sube y lista. Lo que lista puede fallar, o dejar que pase algo mientras."""

    def __init__(
        self,
        there: Sequence[str] = (),
        failure: Exception | None = None,
        meanwhile: Callable[[], None] | None = None,
    ) -> None:
        self.there = list(there)
        self.listed: list[tuple[RemoteSettings, str]] = []
        self._failure = failure
        self._meanwhile = meanwhile

    def try_out(self, settings: RemoteSettings, folder: str) -> None:
        return None

    def upload(self, settings: RemoteSettings, folder: str) -> None:
        return None

    def delete(self, settings: RemoteSettings, folder: str, names: Collection[str]) -> None:
        return None

    def list_backups(self, settings: RemoteSettings, folder: str) -> Sequence[str]:
        self.listed.append((settings, folder))
        if self._meanwhile is not None:
            self._meanwhile()
        if self._failure is not None:
            raise self._failure
        return self.there

    def manifest(self, settings: RemoteSettings, folder: str, backup_id: str) -> Manifest:
        raise BackupFailedError(FailureReason.REMOTE_NOT_FOUND)


class RecordedLog:
    def record(self, entry: AuditEntry) -> None:
        return None


class NoPasswords:
    """El estado no comprueba contrasenas."""

    def confirm_password(self, actor: Principal, password: str) -> bool:
        return False


@pytest.fixture
def install(tmp_path: Path) -> Install:
    return Install(tmp_path)


@pytest.fixture
def files(tmp_path: Path) -> LocalDestinationSettings:
    return LocalDestinationSettings(tmp_path / "secretos")


@pytest.fixture
def state(install: Install) -> SqliteOpsState:
    return SqliteOpsState(install.backups)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def connected(files: LocalDestinationSettings, state: SqliteOpsState) -> None:
    """Un destino ya probado, sin nada visto alli todavia."""
    files.save_new(S3)
    files.promote_new()
    state.save_destination(Destination.connected_to(S3.place, KEY))


def connecting(
    files: LocalDestinationSettings, state: SqliteOpsState, clock: FakeClock, remote: FakeRemote
) -> ConnectDestination:
    return ConnectDestination(
        files, remote, state, RecordedLog(), clock, key_fingerprint=KEY, remote=remote
    )


def uploading(
    install: Install,
    files: LocalDestinationSettings,
    state: SqliteOpsState,
    clock: FakeClock,
    remote: FakeRemote,
) -> UploadBackups:
    store = install.store()
    return UploadBackups(files, remote, store, state, clock, key_fingerprint=KEY)


def panel(install: Install, state: SqliteOpsState, clock: FakeClock, key: str) -> BackupPanel:
    schedule = DailySchedule(3, UTC)
    store = install.store()
    return BackupPanel(
        store, state, schedule, NoPasswords(), has_key=True, clock=clock, key_fingerprint=key
    )


@pytest.mark.usefixtures("connected")
def test_the_list_is_kept_whole_and_most_recent_first(state: SqliteOpsState) -> None:
    state.record_remote_backups(S3.place, [OLDEST, "20261227T020000Z-diaria", OLDER])
    assert state.remote_backups() == ["20261227T020000Z-diaria", OLDER, OLDEST]

    state.record_remote_backups(S3.place, [OLDER])
    assert state.remote_backups() == [OLDER]


@pytest.mark.usefixtures("connected")
def test_a_list_is_kept_only_for_the_destination_that_is_there(state: SqliteOpsState) -> None:
    """Se desconecto, o se cambio por otro, mientras se miraba."""
    state.record_remote_backups(OTHER, [OLDEST])
    assert state.remote_backups() == []

    state.save_destination(Destination())
    state.record_remote_backups(S3.place, [OLDEST])
    assert state.remote_backups() == []


@pytest.mark.usefixtures("connected")
def test_saving_the_destination_forgets_what_was_seen_there(state: SqliteOpsState) -> None:
    """AC-013: el que se conecta empieza sin nada visto. Desconectar tampoco deja nada."""
    state.record_remote_backups(S3.place, [OLDEST])
    state.save_destination(Destination.connected_to(OTHER, KEY))
    assert state.remote_backups() == []

    state.record_remote_backups(OTHER, [OLDEST])
    state.save_destination(Destination())
    assert state.remote_backups() == []


def test_a_state_of_the_version_before_gets_somewhere_to_keep_the_list(tmp_path: Path) -> None:
    SqliteOpsState(tmp_path).destination()
    with closing(sqlite3.connect(tmp_path / STATE_NAME)) as connection:
        connection.executescript("DROP TABLE remote_backup; PRAGMA user_version = 4;")

    state = SqliteOpsState(tmp_path)
    state.save_destination(Destination.connected_to(S3.place, KEY))
    state.record_remote_backups(S3.place, [OLDEST])

    assert state.remote_backups() == [OLDEST]


def test_connecting_looks_at_what_is_there(
    files: LocalDestinationSettings, state: SqliteOpsState, clock: FakeClock
) -> None:
    """AC-014: lo que se subio antes se ve en cuanto se conecta, sin subir nada."""
    files.save_new(S3)
    remote = FakeRemote([OLDEST, OLDER])

    connecting(files, state, clock, remote).run(BackupRequest.new(RequestKind.CONNECT, NOW))

    assert remote.listed == [(S3, key_folder(KEY))]
    assert state.destination() == Destination.connected_to(S3.place, KEY)
    assert state.remote_backups() == [OLDER, OLDEST]


def test_a_destination_whose_copies_cannot_be_seen_is_not_kept(
    files: LocalDestinationSettings, state: SqliteOpsState, clock: FakeClock, connected: None
) -> None:
    """OPS-R015: subir tambien necesita listar. El de antes sigue igual, con lo que se vio."""
    state.record_remote_backups(S3.place, [OLDEST])
    files.save_new(replace(S3, bucket="otro-bucket"))
    remote = FakeRemote(failure=BackupFailedError(FailureReason.REMOTE_UNAUTHORIZED))

    with pytest.raises(BackupFailedError):
        connecting(files, state, clock, remote).run(BackupRequest.new(RequestKind.CONNECT, NOW))

    assert files.new() is None
    assert files.current() == S3
    assert state.destination() == Destination.connected_to(S3.place, KEY)
    assert state.remote_backups() == [OLDEST]


@pytest.mark.usefixtures("connected")
def test_after_uploading_it_looks_at_what_is_there(
    install: Install, files: LocalDestinationSettings, state: SqliteOpsState, clock: FakeClock
) -> None:
    state.record_remote_backups(S3.place, [OLDEST])
    copy = install.take().run(BackupOrigin.DAILY, NOW)
    remote = FakeRemote([copy.id, OLDER])

    uploading(install, files, state, clock, remote).run()

    assert remote.listed == [(S3, key_folder(KEY))]
    assert state.remote_backups() == [copy.id, OLDER]


@pytest.mark.usefixtures("connected")
def test_if_it_cannot_look_the_upload_is_tried_again(
    install: Install, files: LocalDestinationSettings, state: SqliteOpsState, clock: FakeClock
) -> None:
    """AC-213: cuenta como una subida fallida. A la hora no se vuelve a enviar nada."""
    state.record_remote_backups(S3.place, [OLDEST])
    install.take().run(BackupOrigin.DAILY, NOW)
    remote = FakeRemote(failure=BackupFailedError(FailureReason.REMOTE_UNREACHABLE))

    with pytest.raises(BackupFailedError):
        uploading(install, files, state, clock, remote).run()

    assert state.destination().last_upload_at is None
    assert state.destination().last_failure_reason is FailureReason.REMOTE_UNREACHABLE
    assert state.remote_backups() == [OLDEST]


@pytest.mark.usefixtures("connected")
def test_what_was_seen_in_a_destination_that_left_is_not_kept(
    install: Install, files: LocalDestinationSettings, state: SqliteOpsState, clock: FakeClock
) -> None:
    """AC-012: se desconecto mientras se subia."""
    install.take().run(BackupOrigin.DAILY, NOW)

    def disconnect() -> None:
        state.save_destination(Destination())
        files.remove()

    uploading(install, files, state, clock, FakeRemote([OLDEST], meanwhile=disconnect)).run()

    assert state.remote_backups() == []


@pytest.mark.usefixtures("connected")
def test_the_panel_says_what_is_there_and_what_is_also_there(
    install: Install, state: SqliteOpsState, clock: FakeClock
) -> None:
    """AC-010: una copia del servidor que tambien esta alli sale como «tambien fuera»."""
    store = install.store()
    first = install.take(store).run(BackupOrigin.DAILY, NOW)
    clock.advance(hours=1)
    second = install.take(store).run(BackupOrigin.MANUAL, clock())
    state.record_remote_backups(S3.place, [first.id, OLDEST])
    shown = panel(install, state, clock, KEY)

    status = shown.status(ADMIN)
    listed = shown.list_backups(ADMIN, Page(limit=50))

    assert status.remote_backups == [first.id, OLDEST]
    assert status.last_backup is not None
    assert (status.last_backup.backup, status.last_backup.in_drive) == (second, False)
    assert [(each.backup, each.in_drive) for each in listed.items] == [
        (second, False),
        (first, True),
    ]


def test_with_another_key_nothing_is_shown_from_there(
    install: Install, state: SqliteOpsState, clock: FakeClock, connected: None
) -> None:
    """AC-111: lo de alli no se abre con la clave nueva. Hasta la siguiente subida, nada."""
    copy = install.take().run(BackupOrigin.DAILY, NOW)
    state.save_destination(Destination.connected_to(S3.place, OLD_KEY))
    state.record_remote_backups(S3.place, [copy.id, OLDEST])
    shown = panel(install, state, clock, KEY)

    status = shown.status(ADMIN)

    assert status.key_changed
    assert status.remote_backups == []
    assert [each.in_drive for each in shown.list_backups(ADMIN, Page(limit=50)).items] == [False]
