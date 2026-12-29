"""Subir al destino desde `copias`: cuando toca, que se apunta y que se borra alli.

AC-010, AC-012, AC-013, AC-111, AC-112, AC-212, AC-213, OPS-R006 y OPS-R012, con estado.db,
secretos/ y las copias de verdad (TEST-R004). El destino es uno falso: el de verdad, con rclone,
en test_ops_remote_backups.py.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from identity_support import NOW, FakeClock
from ops_support import FILES, Install, sha

from app.contexts.ops.adapters.destination_files import LocalDestinationSettings
from app.contexts.ops.adapters.state_db import SqliteOpsState
from app.contexts.ops.application.panel import BackupPanel
from app.contexts.ops.application.requests import ServeRequests
from app.contexts.ops.application.rotation import RotateBackups
from app.contexts.ops.application.uploading import UploadBackups, upload_due
from app.contexts.ops.domain.backup import (
    Backup,
    BackupFailedError,
    BackupOrigin,
    FailureReason,
    Manifest,
)
from app.contexts.ops.domain.destination import (
    Destination,
    RemoteSettings,
    S3Settings,
    key_folder,
)
from app.contexts.ops.domain.request import BackupRequest, RequestKind, RequestStatus
from app.contexts.ops.domain.schedule import DailySchedule
from app.shared.principal import Principal, Role

OLD_KEY, KEY = "e" * 64, "f" * 64
S3 = S3Settings(
    endpoint="https://s3.example.com",
    region="",
    bucket="copias-del-taller",
    access_key_id="clave-de-prueba",
    secret_access_key="secreto-de-prueba",
)
COPY = Backup(BackupOrigin.DAILY, NOW)
ADMIN = Principal(account_id="cuenta-admin", workshop_id="taller", role=Role.ADMIN)


class FakeRemote:
    """Apunta lo que sube y lo que borra. Puede fallar, o dejar que pase algo mientras sube."""

    def __init__(
        self, failure: Exception | None = None, meanwhile: Callable[[], None] | None = None
    ) -> None:
        self.uploads: list[tuple[RemoteSettings, str]] = []
        self.deletions: list[tuple[RemoteSettings, str, list[str]]] = []
        self._failure = failure
        self._meanwhile = meanwhile

    def upload(self, settings: RemoteSettings, folder: str) -> None:
        self.uploads.append((settings, folder))
        if self._meanwhile is not None:
            self._meanwhile()
        if self._failure is not None:
            raise self._failure

    def delete(self, settings: RemoteSettings, folder: str, names: Collection[str]) -> None:
        self.deletions.append((settings, folder, list(names)))

    def list_backups(self, settings: RemoteSettings, folder: str) -> Sequence[str]:
        return []

    def manifest(self, settings: RemoteSettings, folder: str, backup_id: str) -> Manifest:
        raise BackupFailedError(FailureReason.REMOTE_NOT_FOUND)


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
    """Un destino ya probado, como lo deja `connect` (OPS-R015)."""
    files.save_new(S3)
    files.promote_new()
    state.save_destination(Destination.connected_to(S3.place, KEY))


Uploading = Callable[..., UploadBackups]


@pytest.fixture
def uploading(
    install: Install, files: LocalDestinationSettings, state: SqliteOpsState, clock: FakeClock
) -> Uploading:
    def build(remote: FakeRemote, fingerprint: str | None = KEY) -> UploadBackups:
        store = install.store()
        return UploadBackups(files, remote, store, state, clock, key_fingerprint=fingerprint)

    return build


def later(**delta: float) -> datetime:
    return NOW + timedelta(**delta)


@pytest.mark.parametrize(
    ("destination", "latest", "due"),
    [
        (Destination(), None, False),
        (Destination(), COPY, True),
        (Destination(last_upload_at=later(minutes=5)), COPY, False),
        (Destination(last_upload_at=later(minutes=-5)), COPY, True),
        (Destination(last_failure_at=later(minutes=10)), COPY, False),
        (Destination(last_failure_at=later(minutes=-50)), COPY, True),
        (
            Destination(last_upload_at=later(minutes=-5), last_failure_at=later(minutes=-10)),
            COPY,
            True,
        ),
    ],
)
def test_when_an_upload_is_due(destination: Destination, latest: Backup | None, due: bool) -> None:
    """Una copia mas nueva que la ultima subida buena, y ningun fallo en la ultima hora."""
    assert upload_due(destination, latest, later(minutes=15)) is due


@pytest.mark.usefixtures("connected")
def test_a_new_copy_is_queued_to_go_up_once(
    install: Install, state: SqliteOpsState, uploading: Uploading
) -> None:
    """AC-010: tras la copia, sube sola. Mientras espera, no se pide otra vez."""
    upload = uploading(FakeRemote())
    assert upload.queue_if_due(NOW) is None

    install.take().run(BackupOrigin.DAILY, NOW)
    queued = upload.queue_if_due(NOW)

    assert queued is not None
    assert (queued.kind, queued.requested_by) == (RequestKind.UPLOAD, None)
    assert upload.queue_if_due(NOW) is None
    assert state.open_requests() == [queued]


def test_without_destination_or_key_nothing_is_queued(
    install: Install,
    files: LocalDestinationSettings,
    state: SqliteOpsState,
    uploading: Uploading,
) -> None:
    """AC-012 y OPS-R005: sin destino no se sube nada, y sin clave tampoco."""
    install.take().run(BackupOrigin.DAILY, NOW)
    assert uploading(FakeRemote()).queue_if_due(NOW) is None

    files.save_new(S3)
    files.promote_new()
    state.save_destination(Destination.connected_to(S3.place, KEY))
    assert uploading(FakeRemote(), fingerprint=None).queue_if_due(NOW) is None
    assert state.open_requests() == []


@pytest.mark.usefixtures("connected")
def test_an_upload_goes_to_the_folder_of_the_key_and_is_recorded(
    install: Install, state: SqliteOpsState, clock: FakeClock, uploading: Uploading
) -> None:
    install.take().run(BackupOrigin.DAILY, NOW)
    remote = FakeRemote()
    upload = uploading(remote)
    clock.advance(minutes=2)

    upload.run()

    assert remote.uploads == [(S3, key_folder(KEY))]
    assert state.destination() == Destination(
        place=S3.place, key_fingerprint=KEY, last_upload_at=clock.now
    )
    assert upload.queue_if_due(clock.now) is None


@pytest.mark.usefixtures("connected")
def test_with_another_key_it_starts_in_another_folder(
    install: Install, state: SqliteOpsState, clock: FakeClock, uploading: Uploading
) -> None:
    """AC-111: el panel lo avisa hasta la siguiente subida, que va a otra carpeta."""
    state.save_destination(Destination.connected_to(S3.place, OLD_KEY))
    store = install.store()
    install.take(store).run(BackupOrigin.DAILY, NOW)
    panel = BackupPanel(
        store,
        state,
        DailySchedule(3, UTC),
        NoPasswords(),
        has_key=True,
        clock=clock,
        key_fingerprint=KEY,
    )
    assert panel.status(ADMIN).key_changed

    remote = FakeRemote()
    uploading(remote).run()

    assert remote.uploads == [(S3, key_folder(KEY))]
    assert state.destination().key_fingerprint == KEY
    assert not panel.status(ADMIN).key_changed


@pytest.mark.usefixtures("connected")
@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        (BackupFailedError(FailureReason.REMOTE_UNREACHABLE), FailureReason.REMOTE_UNREACHABLE),
        (BackupFailedError(FailureReason.REMOTE_UNAUTHORIZED), FailureReason.REMOTE_UNAUTHORIZED),
        (RuntimeError("rclone ha terminado con el codigo 7"), FailureReason.UNEXPECTED_ERROR),
    ],
)
def test_a_failed_upload_is_recorded_and_tried_again_in_an_hour(
    install: Install,
    state: SqliteOpsState,
    clock: FakeClock,
    uploading: Uploading,
    failure: Exception,
    reason: FailureReason,
) -> None:
    """AC-212 y AC-213: el destino dice el motivo, y no se vuelve a intentar hasta la hora."""
    install.take().run(BackupOrigin.DAILY, NOW)
    state.add_remote_deletions(["20261201T020000Z-diaria"])
    upload = uploading(FakeRemote(failure))

    with pytest.raises(type(failure)):
        upload.run()

    assert state.destination() == Destination(
        place=S3.place, key_fingerprint=KEY, last_failure_at=clock.now, last_failure_reason=reason
    )
    assert state.remote_deletions() == ["20261201T020000Z-diaria"]
    assert upload.queue_if_due(clock.now + timedelta(minutes=59)) is None
    assert upload.queue_if_due(clock.now + timedelta(hours=1)) is not None


def test_a_destination_disconnected_while_uploading_does_not_come_back(
    install: Install,
    files: LocalDestinationSettings,
    state: SqliteOpsState,
    uploading: Uploading,
    connected: None,
) -> None:
    """AC-012: la subida termina, pero no apunta nada en un destino que ya no esta."""
    install.take().run(BackupOrigin.DAILY, NOW)

    def disconnect() -> None:
        state.save_destination(Destination())
        files.remove()

    uploading(FakeRemote(meanwhile=disconnect)).run()

    assert state.destination() == Destination()


def test_it_needs_a_destination_its_access_data_and_the_key(
    files: LocalDestinationSettings, state: SqliteOpsState, uploading: Uploading
) -> None:
    remote = FakeRemote()
    with pytest.raises(BackupFailedError) as without_destination:
        uploading(remote).run()
    assert without_destination.value.reason is FailureReason.NOT_CONNECTED

    state.save_destination(Destination.connected_to(S3.place, KEY))
    with pytest.raises(BackupFailedError) as without_access_data:
        uploading(remote).run()
    assert without_access_data.value.reason is FailureReason.NOT_CONNECTED

    files.save_new(replace(S3, bucket="otro-bucket"))
    files.promote_new()
    with pytest.raises(BackupFailedError) as other_place:
        uploading(remote).run()
    assert other_place.value.reason is FailureReason.NOT_CONNECTED

    with pytest.raises(BackupFailedError) as without_key:
        uploading(remote, fingerprint=None).run()
    assert without_key.value.reason is FailureReason.NO_KEY
    assert remote.uploads == []
    assert state.destination().last_failure_reason is FailureReason.NO_KEY


@pytest.mark.usefixtures("connected")
def test_what_rotated_is_deleted_there_unless_it_is_back(
    install: Install, state: SqliteOpsState, uploading: Uploading
) -> None:
    """AC-112 y OPS-R006: lo que roto, por su nombre. Un contenido que vuelve a usar una copia
    nueva, y una copia que sigue en la lista, no se borran alli."""
    store = install.store()
    kept = install.take(store).run(BackupOrigin.DAILY, NOW)
    photo, gone_content = sha(FILES["fotos/coche.jpg"]), sha(b"ya no lo usa nadie")
    gone_copy = "20261201T020000Z-diaria"
    state.add_remote_deletions([gone_copy, gone_content, photo, kept.id])
    remote = FakeRemote()

    uploading(remote).run()

    assert remote.deletions == [(S3, key_folder(KEY), [gone_copy, gone_content])]
    assert state.remote_deletions() == []


@pytest.mark.usefixtures("connected")
def test_an_upload_request_is_served_in_its_turn(
    install: Install, state: SqliteOpsState, clock: FakeClock, uploading: Uploading
) -> None:
    store = install.store()
    install.take(store).run(BackupOrigin.DAILY, NOW)
    serve = ServeRequests(
        state, install.take(store), RotateBackups(store, UTC), clock, upload=uploading(FakeRemote())
    )
    done = BackupRequest.new(RequestKind.UPLOAD, clock(), requested_by="cuenta-admin")
    state.enqueue(done)

    finished = serve.run_next()

    assert finished is not None
    assert (finished.status, finished.backup_id) == (RequestStatus.DONE, None)
    assert state.destination().last_upload_at == clock.now


def test_rotation_notes_what_to_delete_there_before_deleting_here(
    install: Install, state: SqliteOpsState
) -> None:
    """OPS-R006 y DATA-R014: si no se puede apuntar, aqui tampoco se borra nada."""
    store = install.store()
    # Una previa vive 14 dias.
    old = install.take(store).run(BackupOrigin.BEFORE_RESTORE, NOW - timedelta(days=15))
    install.put("fotos/coche.jpg", b"otra foto")
    install.take(store).run(BackupOrigin.DAILY, NOW)
    photo = sha(FILES["fotos/coche.jpg"])

    class Unwritable(SqliteOpsState):
        def add_remote_deletions(self, names: Collection[str]) -> None:
            raise BackupFailedError(FailureReason.TARGET_UNAVAILABLE)

    with pytest.raises(BackupFailedError):
        RotateBackups(store, UTC, Unwritable(install.backups)).run(NOW)
    assert old in store.list()

    RotateBackups(store, UTC, state).run(NOW)

    assert old not in store.list()
    assert state.remote_deletions() == sorted([old.id, photo])
