"""`estado.db`, con una base SQLite real y temporal (TEST-R004). OPS-R010 y OPS-R011."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from identity_support import at_once

from app.contexts.ops.adapters.state_db import SCHEMA_VERSION, STATE_NAME, SqliteOpsState
from app.contexts.ops.domain.backup import BackupFailedError, FailureReason
from app.contexts.ops.domain.destination import Destination, DestinationKind, RemotePlace
from app.contexts.ops.domain.request import BackupRequest, RequestKind, RequestStatus

NOW = datetime(2026, 12, 26, 9, 0, 0, 250000, tzinfo=UTC)


@pytest.fixture
def state(tmp_path: Path) -> SqliteOpsState:
    return SqliteOpsState(tmp_path / "backups")


def new(minutes: float = 0, kind: RequestKind = RequestKind.BACKUP) -> BackupRequest:
    return BackupRequest.new(kind, NOW + timedelta(minutes=minutes), requested_by="cuenta-admin")


def test_a_request_comes_back_as_it_was_left(state: SqliteOpsState) -> None:
    request = BackupRequest.new(
        RequestKind.EXPORT, NOW, requested_by="cuenta-admin", backup_id="20261226T020000Z-diaria"
    )
    state.enqueue(request)
    assert state.get(request.id) == request

    failed = request.started(NOW).failed(NOW + timedelta(seconds=1), FailureReason.STORAGE_FULL)
    state.save(failed)
    assert state.get(request.id) == failed


def test_an_unknown_request_is_nothing(state: SqliteOpsState) -> None:
    assert state.get("no-existe") is None


def test_only_a_pending_request_is_enqueued(state: SqliteOpsState) -> None:
    with pytest.raises(ValueError, match="pendiente"):
        state.enqueue(new().started(NOW))


def test_requests_are_taken_in_order_one_at_a_time(state: SqliteOpsState) -> None:
    """AC-109 y OPS-R010: el siguiente no empieza hasta que termina el que esta en curso."""
    first, tied_earlier, tied_later = new(0), new(1), new(1)
    # Cuenta cuando se pidio cada uno y, a la misma hora, cual llego antes.
    for request in (tied_earlier, first, tied_later):
        state.enqueue(request)

    taken = state.take_next(NOW)
    assert taken is not None
    assert (taken.id, taken.status, taken.started_at) == (first.id, RequestStatus.RUNNING, NOW)
    assert state.take_next(NOW) is None

    state.save(taken.done(NOW))
    following = state.take_next(NOW)
    assert following is not None
    assert following.id == tied_earlier.id


def test_nothing_to_take(state: SqliteOpsState) -> None:
    assert state.take_next(NOW) is None


def test_a_restore_is_enqueued_only_alone(state: SqliteOpsState) -> None:
    """AC-204: con otro pendiente o en curso no entra. Uno terminado no estorba."""
    restore = new(kind=RequestKind.RESTORE)
    state.enqueue(new())
    assert not state.enqueue_alone(restore)

    taken = state.take_next(NOW)
    assert taken is not None
    assert not state.enqueue_alone(restore)

    state.save(taken.done(NOW))
    assert state.enqueue_alone(restore)
    assert state.get(restore.id) == restore
    assert state.open_requests() == [restore]


def test_only_a_pending_request_is_enqueued_alone(state: SqliteOpsState) -> None:
    with pytest.raises(ValueError, match="pendiente"):
        state.enqueue_alone(new(kind=RequestKind.RESTORE).started(NOW))


def test_two_restores_asked_at_once_leave_one(tmp_path: Path) -> None:
    """Lo mira y lo apunta en la misma transaccion, aunque los pidan dos procesos."""
    target = tmp_path / "backups"
    SqliteOpsState(target).open_requests()

    entered = at_once(
        4, lambda: SqliteOpsState(target).enqueue_alone(new(kind=RequestKind.RESTORE))
    )

    assert sorted(entered) == [False, False, False, True]
    assert len(SqliteOpsState(target).open_requests()) == 1


def test_open_requests_are_the_pending_and_running_in_order(state: SqliteOpsState) -> None:
    done, running, waiting = new(0), new(1), new(2)
    for request in (done, running, waiting):
        state.enqueue(request)
    state.save(done.started(NOW).done(NOW))
    state.save(running.started(NOW))

    assert [request.id for request in state.open_requests()] == [running.id, waiting.id]


def test_the_last_failure_of_a_period(state: SqliteOpsState) -> None:
    old, recent, latest, done = new(0), new(1), new(2), new(3)
    for request in (old, recent, latest, done):
        state.enqueue(request)
    state.save(old.started(NOW).failed(NOW - timedelta(days=8), FailureReason.DAMAGED))
    state.save(latest.started(NOW).failed(NOW, FailureReason.TARGET_UNAVAILABLE))
    state.save(recent.started(NOW).failed(NOW - timedelta(days=1), FailureReason.STORAGE_FULL))
    state.save(done.started(NOW).done(NOW + timedelta(hours=1)))

    last = state.last_failure(NOW - timedelta(days=7))
    assert last is not None
    assert (last.id, last.reason) == (latest.id, FailureReason.TARGET_UNAVAILABLE)
    assert state.last_failure(NOW + timedelta(minutes=1)) is None


def test_finished_requests_are_removed_after_a_while(state: SqliteOpsState) -> None:
    old_done, old_failed, recent, waiting = new(0), new(1), new(2), new(3)
    for request in (old_done, old_failed, recent, waiting):
        state.enqueue(request)
    month_ago = NOW - timedelta(days=31)
    state.save(old_done.started(month_ago).done(month_ago))
    state.save(old_failed.started(month_ago).failed(month_ago, FailureReason.INTERRUPTED))
    state.save(recent.started(NOW).done(NOW))

    assert state.remove_finished_before(NOW - timedelta(days=30)) == 2

    assert state.get(old_done.id) is None
    assert state.get(old_failed.id) is None
    assert state.get(recent.id) is not None
    assert state.get(waiting.id) is not None


def test_the_api_and_copias_share_it(tmp_path: Path) -> None:
    """Cada proceso la abre por su cuenta: lo que deja uno lo ve el otro."""
    api, copias = SqliteOpsState(tmp_path), SqliteOpsState(tmp_path)
    request = new()
    api.enqueue(request)
    taken = copias.take_next(NOW)
    assert taken is not None
    assert api.get(request.id) == taken


def test_it_lives_beside_the_backups_with_its_schema_version(tmp_path: Path) -> None:
    """OPS-R011: fuera de la base principal. Su esquema lo pone el adaptador (PERS-R004)."""
    SqliteOpsState(tmp_path / "backups").enqueue(new())

    database = tmp_path / "backups" / STATE_NAME
    with closing(sqlite3.connect(database)) as connection:
        (version,) = connection.execute("PRAGMA user_version").fetchone()
        (mode,) = connection.execute("PRAGMA journal_mode").fetchone()
    assert (version, mode) == (SCHEMA_VERSION, "wal")


def test_opening_it_again_keeps_what_it_had(tmp_path: Path) -> None:
    request = new()
    SqliteOpsState(tmp_path).enqueue(request)
    assert SqliteOpsState(tmp_path).get(request.id) == request


@pytest.mark.parametrize("broken", ["carpeta", "base"])
def test_an_unusable_target_gives_only_its_reason(tmp_path: Path, broken: str) -> None:
    """AC-202: un disco que no esta, o en el que no se puede escribir."""
    target = tmp_path / "backups"
    if broken == "carpeta":
        target.write_text("no es una carpeta")
    else:
        (target / STATE_NAME).mkdir(parents=True)

    with pytest.raises(BackupFailedError) as failure:
        SqliteOpsState(target).open_requests()
    assert failure.value.reason is FailureReason.TARGET_UNAVAILABLE


# --- Hasta donde llego una restauracion (AC-108)


def test_the_progress_of_a_restoration_is_kept(state: SqliteOpsState) -> None:
    """Quien guarda el final puede tener el encargo de antes de apuntarlo: no se pierde."""
    request = BackupRequest.new(RequestKind.RESTORE, NOW, backup_id="20261225T030000Z-diaria")
    state.enqueue(request)
    started = state.take_next(NOW)
    assert started is not None
    replacing = started.with_previous("20261226T090000Z-previa").replacing()
    state.save(replacing)
    assert state.get(request.id) == replacing

    state.save(started.done(NOW + timedelta(minutes=2)))

    finished = state.get(request.id)
    assert finished is not None
    assert finished.status is RequestStatus.DONE
    assert (finished.previous_backup_id, finished.replacing_database) == (
        "20261226T090000Z-previa",
        True,
    )


def _first_version(folder: Path) -> None:
    """La que dejo la version anterior de `copias`, con un encargo."""
    with closing(sqlite3.connect(folder / STATE_NAME)) as connection:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.executescript(
            """
            CREATE TABLE backup_request (
                id TEXT PRIMARY KEY, kind TEXT NOT NULL, backup_id TEXT, status TEXT NOT NULL,
                reason TEXT, requested_by TEXT, requested_at TEXT NOT NULL, started_at TEXT,
                finished_at TEXT
            );
            INSERT INTO backup_request VALUES
                ('viejo', 'backup', NULL, 'pending', NULL, NULL, '2026-12-26T09:00:00.000000Z',
                 NULL, NULL);
            PRAGMA user_version = 1;
            """
        )


def test_a_first_version_state_is_brought_up_to_date(tmp_path: Path) -> None:
    _first_version(tmp_path)

    old = SqliteOpsState(tmp_path).get("viejo")

    assert old == BackupRequest(
        id="viejo", kind=RequestKind.BACKUP, requested_at=NOW.replace(microsecond=0)
    )
    with closing(sqlite3.connect(tmp_path / STATE_NAME)) as connection:
        assert connection.execute("PRAGMA user_version").fetchone() == (SCHEMA_VERSION,)
    assert SCHEMA_VERSION == 5


def test_two_processes_bringing_it_up_to_date_at_once_do_it_once(tmp_path: Path) -> None:
    """La API y `copias` arrancan a la vez con la version nueva: la segunda ve lo de la primera."""
    _first_version(tmp_path)

    opened = at_once(4, lambda: len(SqliteOpsState(tmp_path).open_requests()))

    assert opened == [1, 1, 1, 1]


def test_there_is_no_destination_until_one_is_saved(state: SqliteOpsState) -> None:
    assert state.destination() == Destination()


def test_the_destination_comes_back_as_it_was_left(state: SqliteOpsState) -> None:
    """Donde esta y como le fue. Nunca sus datos de acceso: no tiene donde guardarlos."""
    place = RemotePlace(DestinationKind.S3, "s3.example.com:9000", "copias-del-taller")
    connected = Destination(
        place=place,
        key_fingerprint="f" * 64,
        last_upload_at=NOW,
        last_failure_at=NOW + timedelta(hours=1),
        last_failure_reason=FailureReason.REMOTE_HOST_CHANGED,
    )
    state.save_destination(connected)
    assert state.destination() == connected

    state.save_destination(Destination.connected_to(place, "e" * 64))
    assert state.destination() == Destination(place=place, key_fingerprint="e" * 64)


def test_a_disconnected_destination_has_no_place(state: SqliteOpsState) -> None:
    sftp = RemotePlace(DestinationKind.SFTP, "copias.example.net", "")
    state.save_destination(Destination.connected_to(sftp, "f" * 64))

    state.save_destination(Destination())

    assert state.destination() == Destination()
    assert not state.destination().connected


def test_a_first_version_state_has_no_destination(tmp_path: Path) -> None:
    _first_version(tmp_path)

    assert SqliteOpsState(tmp_path).destination() == Destination()


BUCKET = RemotePlace(DestinationKind.S3, "s3.example.com", "copias-del-taller")
OLD_KEY, NEW_KEY = "f" * 64, "e" * 64


def test_an_upload_is_recorded_with_its_key(state: SqliteOpsState) -> None:
    state.save_destination(Destination.connected_to(BUCKET, OLD_KEY))

    state.record_upload_failure(BUCKET, FailureReason.REMOTE_UNREACHABLE, NOW)
    state.record_upload(BUCKET, NEW_KEY, NOW + timedelta(hours=1))

    assert state.destination() == Destination(
        place=BUCKET,
        key_fingerprint=NEW_KEY,
        last_upload_at=NOW + timedelta(hours=1),
        last_failure_at=NOW,
        last_failure_reason=FailureReason.REMOTE_UNREACHABLE,
    )


def test_an_upload_does_not_bring_back_a_destination_that_left(state: SqliteOpsState) -> None:
    """Se desconecto, o se cambio por otro, mientras se subia."""
    other = RemotePlace(DestinationKind.SFTP, "copias.example.net", "")
    state.save_destination(Destination.connected_to(BUCKET, OLD_KEY))
    state.save_destination(Destination())
    state.record_upload(BUCKET, NEW_KEY, NOW)
    state.record_upload_failure(BUCKET, FailureReason.REMOTE_FULL, NOW)
    assert state.destination() == Destination()

    state.save_destination(Destination.connected_to(other, OLD_KEY))
    state.record_upload(BUCKET, NEW_KEY, NOW)
    state.record_upload_failure(BUCKET, FailureReason.REMOTE_FULL, NOW)
    assert state.destination() == Destination.connected_to(other, OLD_KEY)


def test_what_to_delete_outside_is_kept_once_until_forgotten(state: SqliteOpsState) -> None:
    """OPS-R006: lo que la rotacion quito, hasta que se quita tambien en el destino."""
    content = "a" * 64
    state.add_remote_deletions(["20261226T020000Z-diaria", content])
    state.add_remote_deletions([content, "20261227T020000Z-diaria"])
    state.add_remote_deletions([])

    assert state.remote_deletions() == [
        "20261226T020000Z-diaria",
        "20261227T020000Z-diaria",
        content,
    ]

    state.forget_remote_deletions(["20261226T020000Z-diaria", content, "no-estaba"])
    assert state.remote_deletions() == ["20261227T020000Z-diaria"]


def test_a_state_of_the_version_before_gets_somewhere_to_keep_deletions(tmp_path: Path) -> None:
    SqliteOpsState(tmp_path).destination()
    with closing(sqlite3.connect(tmp_path / STATE_NAME)) as connection:
        connection.executescript("DROP TABLE remote_deletion; PRAGMA user_version = 3;")

    state = SqliteOpsState(tmp_path)
    state.add_remote_deletions(["20261226T020000Z-diaria"])

    assert state.remote_deletions() == ["20261226T020000Z-diaria"]
