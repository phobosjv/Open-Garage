"""El encargo `connect` en `copias`: probar el destino nuevo y quedarse con el solo si va.

AC-009, AC-013, AC-211 y OPS-R015, con estado.db y secretos/ de verdad (TEST-R004). El destino es
uno falso: el de verdad, con rclone, en test_ops_remote.py.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC
from pathlib import Path

import pytest
from identity_support import FakeClock
from ops_support import Install

from app.contexts.ops.adapters.destination_files import (
    CURRENT_NAME,
    NEW_NAME,
    LocalDestinationSettings,
)
from app.contexts.ops.adapters.state_db import SqliteOpsState
from app.contexts.ops.application.destinations import ConnectDestination
from app.contexts.ops.application.requests import ServeRequests
from app.contexts.ops.application.rotation import RotateBackups
from app.contexts.ops.domain.backup import BackupFailedError, FailureReason
from app.contexts.ops.domain.destination import (
    Destination,
    RemoteSettings,
    S3Settings,
    SftpSettings,
    key_folder,
)
from app.contexts.ops.domain.request import BackupRequest, RequestKind, RequestStatus
from app.shared.audit import AuditEntry

FINGERPRINT = "f" * 64
ADMIN = "cuenta-admin"
S3 = S3Settings(
    endpoint="https://s3.example.com",
    region="",
    bucket="copias-del-taller",
    access_key_id="clave-de-prueba",
    secret_access_key="secreto-de-prueba",
)
SFTP = SftpSettings(
    host="copias.example.net",
    port=22,
    user="taller",
    password="contraseña de prueba",
    folder="",
    host_key="copias.example.net ssh-ed25519 AAAA",
)


class FakeMirror:
    """Apunta lo que prueba. Puede fallar, o dejar que pase algo mientras prueba."""

    def __init__(
        self, failure: Exception | None = None, meanwhile: Callable[[], None] | None = None
    ) -> None:
        self.tried: list[tuple[RemoteSettings, str]] = []
        self._failure = failure
        self._meanwhile = meanwhile

    def try_out(self, settings: RemoteSettings, folder: str) -> None:
        self.tried.append((settings, folder))
        if self._meanwhile is not None:
            self._meanwhile()
        if self._failure is not None:
            raise self._failure


class RecordedLog:
    def __init__(self) -> None:
        self.entries: list[AuditEntry] = []

    def record(self, entry: AuditEntry) -> None:
        self.entries.append(entry)


@pytest.fixture
def install(tmp_path: Path) -> Install:
    return Install(tmp_path)


@pytest.fixture
def secrets(tmp_path: Path) -> Path:
    return tmp_path / "secretos"


@pytest.fixture
def files(secrets: Path) -> LocalDestinationSettings:
    return LocalDestinationSettings(secrets)


@pytest.fixture
def state(install: Install) -> SqliteOpsState:
    return SqliteOpsState(install.backups)


@pytest.fixture
def log() -> RecordedLog:
    return RecordedLog()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


Connecting = Callable[..., ConnectDestination]


@pytest.fixture
def connecting(
    files: LocalDestinationSettings, state: SqliteOpsState, log: RecordedLog, clock: FakeClock
) -> Connecting:
    def build(mirror: FakeMirror, fingerprint: str | None = FINGERPRINT) -> ConnectDestination:
        return ConnectDestination(files, mirror, state, log, clock, key_fingerprint=fingerprint)

    return build


def serving(
    install: Install, state: SqliteOpsState, clock: FakeClock, connect: ConnectDestination
) -> ServeRequests:
    store = install.store()
    return ServeRequests(
        state, install.take(store), RotateBackups(store, UTC), clock, connect=connect
    )


def asked(state: SqliteOpsState, clock: FakeClock) -> BackupRequest:
    """Lo que deja la API al guardar un destino."""
    request = BackupRequest.new(RequestKind.CONNECT, clock(), requested_by=ADMIN)
    state.enqueue(request)
    return request


def connected_before(files: LocalDestinationSettings, state: SqliteOpsState) -> Destination:
    """Un destino SFTP conectado, con su subida y su fallo."""
    files.save_new(SFTP)
    files.promote_new()
    before = Destination(
        place=SFTP.place,
        key_fingerprint=FINGERPRINT,
        last_upload_at=FakeClock().now,
        last_failure_reason=FailureReason.REMOTE_FULL,
    )
    state.save_destination(before)
    return before


def test_a_destination_that_works_takes_the_place_of_the_one_before(
    connecting: Connecting,
    files: LocalDestinationSettings,
    state: SqliteOpsState,
    log: RecordedLog,
    clock: FakeClock,
    secrets: Path,
) -> None:
    """AC-009 y AC-013: se prueba en la carpeta de la clave. El nuevo empieza sin subidas ni
    fallos, y queda anotado quien lo conecto."""
    connected_before(files, state)
    files.save_new(S3)
    mirror = FakeMirror()

    connecting(mirror).run(asked(state, clock).started(clock()))

    assert mirror.tried == [(S3, key_folder(FINGERPRINT))]
    assert state.destination() == Destination.connected_to(S3.place, FINGERPRINT)
    assert sorted(path.name for path in secrets.iterdir()) == [CURRENT_NAME]
    assert files.new() is None
    assert [(e.action, e.target_id, e.actor_account_id) for e in log.entries] == [
        ("backup.destination_connected", "s3:s3.example.com", ADMIN)
    ]


@pytest.mark.parametrize(
    "failure", [BackupFailedError(FailureReason.REMOTE_UNAUTHORIZED), RuntimeError("inesperado")]
)
def test_one_that_fails_is_forgotten_and_the_one_before_stays(
    connecting: Connecting,
    files: LocalDestinationSettings,
    state: SqliteOpsState,
    log: RecordedLog,
    clock: FakeClock,
    secrets: Path,
    failure: Exception,
) -> None:
    """AC-013 y OPS-R015: tambien con un fallo inesperado."""
    before = connected_before(files, state)
    files.save_new(S3)

    with pytest.raises(type(failure)):
        connecting(FakeMirror(failure)).run(asked(state, clock).started(clock()))

    assert state.destination() == before
    assert sorted(path.name for path in secrets.iterdir()) == [CURRENT_NAME]
    assert log.entries == []


@pytest.mark.parametrize(
    ("fingerprint", "saved", "reason"),
    [(None, True, FailureReason.NO_KEY), (FINGERPRINT, False, FailureReason.NOT_CONNECTED)],
)
def test_without_the_key_or_its_data_nothing_is_tried(
    connecting: Connecting,
    files: LocalDestinationSettings,
    state: SqliteOpsState,
    clock: FakeClock,
    fingerprint: str | None,
    saved: bool,
    reason: FailureReason,
) -> None:
    """Sin sus datos, se desconecto mientras esperaba."""
    if saved:
        files.save_new(S3)
    mirror = FakeMirror()

    with pytest.raises(BackupFailedError) as caught:
        connecting(mirror, fingerprint).run(asked(state, clock).started(clock()))

    assert caught.value.reason is reason
    assert mirror.tried == []
    assert files.new() is None
    assert state.destination() == Destination()


def test_disconnected_while_it_is_tried(
    connecting: Connecting, files: LocalDestinationSettings, state: SqliteOpsState, clock: FakeClock
) -> None:
    """El `admin` lo desconecta a mitad: no se conecta despues."""
    files.save_new(S3)
    mirror = FakeMirror(meanwhile=files.remove)

    with pytest.raises(BackupFailedError) as caught:
        connecting(mirror).run(asked(state, clock).started(clock()))

    assert caught.value.reason is FailureReason.NOT_CONNECTED
    assert state.destination() == Destination()


def test_copias_does_it_as_one_more_request(
    install: Install,
    connecting: Connecting,
    files: LocalDestinationSettings,
    state: SqliteOpsState,
    clock: FakeClock,
) -> None:
    """No deja ninguna copia."""
    files.save_new(S3)
    request = asked(state, clock)

    finished = serving(install, state, clock, connecting(FakeMirror())).run_next()

    assert finished is not None
    assert (finished.id, finished.status, finished.backup_id) == (
        request.id,
        RequestStatus.DONE,
        None,
    )
    assert state.destination().connected


def test_copias_says_why_it_failed(
    install: Install,
    connecting: Connecting,
    files: LocalDestinationSettings,
    state: SqliteOpsState,
    clock: FakeClock,
) -> None:
    files.save_new(S3)
    asked(state, clock)
    failure = BackupFailedError(FailureReason.REMOTE_NOT_FOUND)

    finished = serving(install, state, clock, connecting(FakeMirror(failure))).run_next()

    assert finished is not None
    assert (finished.status, finished.reason) == (
        RequestStatus.FAILED,
        FailureReason.REMOTE_NOT_FOUND,
    )


def test_a_test_cut_short_is_forgotten_when_copias_starts(
    install: Install,
    connecting: Connecting,
    files: LocalDestinationSettings,
    state: SqliteOpsState,
    clock: FakeClock,
    secrets: Path,
) -> None:
    """Nadie lo va a terminar: sus datos no deben quedarse en el servidor."""
    files.save_new(S3)
    asked(state, clock)
    state.take_next(clock())

    cut = serving(install, state, clock, connecting(FakeMirror())).recover()

    assert [(request.kind, request.reason) for request in cut] == [
        (RequestKind.CONNECT, FailureReason.INTERRUPTED)
    ]
    assert not (secrets / NEW_NAME).exists()
