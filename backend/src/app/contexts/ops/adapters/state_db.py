"""`estado.db`: los encargos, el destino de las copias y el latido de `copias`, junto a ellas
(OPS-R011, SYS-R003).

No pasa por Alembic, que lleva solo la base principal: sus tablas las crea este adaptador al
abrirla, y `user_version` dice que version del esquema tiene (excepcion de PERS-R004).
"""

from __future__ import annotations

import errno
import sqlite3
from collections.abc import Collection, Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from app.contexts.ops.adapters import state_destination
from app.contexts.ops.adapters.state_destination import Row, moment, text, text_or_none
from app.contexts.ops.domain.backup import BackupFailedError, FailureReason
from app.contexts.ops.domain.destination import Destination, RemotePlace
from app.contexts.ops.domain.request import BackupRequest, RequestKind, RequestStatus
from app.platform.db import BUSY_TIMEOUT_MS

STATE_NAME = "estado.db"
# Cada version del esquema, con lo que anade a la anterior. Una estado.db vieja se pone al dia
# al abrirla.
_SCHEMA_STEPS = (
    (
        """
        CREATE TABLE IF NOT EXISTS backup_request (
            id TEXT PRIMARY KEY,
            kind TEXT NOT NULL,
            backup_id TEXT,
            status TEXT NOT NULL,
            reason TEXT,
            requested_by TEXT,
            requested_at TEXT NOT NULL,
            started_at TEXT,
            finished_at TEXT
        )
        """,
        """
        CREATE INDEX IF NOT EXISTS backup_request_by_status
        ON backup_request (status, requested_at)
        """,
    ),
    # Hasta donde llego una restauracion (AC-108).
    (
        "ALTER TABLE backup_request ADD COLUMN previous_backup_id TEXT",
        "ALTER TABLE backup_request ADD COLUMN replacing_database INTEGER NOT NULL DEFAULT 0",
    ),
    # El destino fuera del servidor, en una sola fila. Sin fila, no hay destino (ADR-0025).
    (
        """
        CREATE TABLE IF NOT EXISTS destination (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            connected INTEGER NOT NULL,
            kind TEXT,
            host TEXT,
            path TEXT,
            key_fingerprint TEXT,
            last_upload_at TEXT,
            last_failure_at TEXT,
            last_failure_reason TEXT
        )
        """,
    ),
    # Lo que la rotacion quito y falta quitar en el destino (OPS-R006).
    ("CREATE TABLE IF NOT EXISTS remote_deletion (name TEXT PRIMARY KEY)",),
    # Las copias enteras que hay en el destino, segun la ultima vez que se miro.
    ("CREATE TABLE IF NOT EXISTS remote_backup (id TEXT PRIMARY KEY)",),
    # El ultimo latido de `copias` (ADR-0028).
    ("CREATE TABLE IF NOT EXISTS heartbeat (service TEXT PRIMARY KEY, beat_at TEXT NOT NULL)",),
)
SCHEMA_VERSION = len(_SCHEMA_STEPS)


_INSERT = """
INSERT INTO backup_request (
    id, kind, backup_id, status, reason, requested_by, requested_at, started_at, finished_at,
    previous_backup_id, replacing_database
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""
# Lo que ya se apunto de una restauracion no se pierde: quien guarda el final puede tener el
# encargo de antes de apuntarlo.
_UPSERT = (
    _INSERT
    + """
ON CONFLICT (id) DO UPDATE SET
    backup_id = excluded.backup_id, status = excluded.status, reason = excluded.reason,
    started_at = excluded.started_at, finished_at = excluded.finished_at,
    previous_backup_id = coalesce(excluded.previous_backup_id, previous_backup_id),
    replacing_database = max(excluded.replacing_database, replacing_database)
"""
)
_BY_ID = """
SELECT id, kind, backup_id, status, reason, requested_by, requested_at, started_at, finished_at,
    previous_backup_id, replacing_database
FROM backup_request WHERE id = ?
"""
_ANY_RUNNING = "SELECT 1 FROM backup_request WHERE status = 'running'"
_ANY_OPEN = "SELECT 1 FROM backup_request WHERE status IN ('pending', 'running')"
_NEXT_PENDING = """
SELECT id, kind, backup_id, status, reason, requested_by, requested_at, started_at, finished_at,
    previous_backup_id, replacing_database
FROM backup_request WHERE status = 'pending' ORDER BY requested_at, rowid LIMIT 1
"""
_START = "UPDATE backup_request SET status = 'running', started_at = ? WHERE id = ?"
_OPEN = """
SELECT id, kind, backup_id, status, reason, requested_by, requested_at, started_at, finished_at,
    previous_backup_id, replacing_database
FROM backup_request WHERE status IN ('pending', 'running') ORDER BY requested_at, rowid
"""
_LAST_FAILURE = """
SELECT id, kind, backup_id, status, reason, requested_by, requested_at, started_at, finished_at,
    previous_backup_id, replacing_database
FROM backup_request WHERE status = 'failed' AND finished_at >= ?
ORDER BY finished_at DESC, rowid DESC LIMIT 1
"""
_REMOVE_FINISHED = (
    "DELETE FROM backup_request WHERE status IN ('done', 'failed') AND finished_at < ?"
)
_BEAT = """
INSERT INTO heartbeat (service, beat_at) VALUES (?, ?)
ON CONFLICT (service) DO UPDATE SET beat_at = excluded.beat_at
"""
_LAST_BEAT = "SELECT beat_at FROM heartbeat WHERE service = ?"
_UNREACHABLE = {
    sqlite3.SQLITE_CANTOPEN,
    sqlite3.SQLITE_IOERR,
    sqlite3.SQLITE_READONLY,
    sqlite3.SQLITE_PERM,
}


def _reason(error: OSError | sqlite3.Error) -> FailureReason | None:
    """El disco lleno, o uno que no esta montado. Lo demas sigue como estaba."""
    if isinstance(error, OSError):
        full = error.errno == errno.ENOSPC
        return FailureReason.STORAGE_FULL if full else FailureReason.TARGET_UNAVAILABLE
    code = error.sqlite_errorcode & 0xFF
    if code == sqlite3.SQLITE_FULL:
        return FailureReason.STORAGE_FULL
    return FailureReason.TARGET_UNAVAILABLE if code in _UNREACHABLE else None


@contextmanager
def _state_errors() -> Iterator[None]:
    try:
        yield
    except (OSError, sqlite3.Error) as error:
        reason = _reason(error)
        if reason is None:
            raise
        raise BackupFailedError(reason) from error


@contextmanager
def _transaction(connection: sqlite3.Connection) -> Iterator[None]:
    """Si algo falla, no se confirma: al cerrar la conexion, SQLite lo deshace."""
    connection.execute("BEGIN IMMEDIATE")
    yield
    connection.execute("COMMIT")


class SqliteOpsState:
    def __init__(self, target: Path) -> None:
        self._path = target / STATE_NAME
        self._ready = False

    def enqueue(self, request: BackupRequest) -> None:
        if request.status is not RequestStatus.PENDING:
            raise ValueError("Un encargo nuevo esta pendiente")
        with self._connection() as connection:
            connection.execute(_INSERT, _row(request))

    def enqueue_alone(self, request: BackupRequest) -> bool:
        if request.status is not RequestStatus.PENDING:
            raise ValueError("Un encargo nuevo esta pendiente")
        with self._connection() as connection, _transaction(connection):
            if connection.execute(_ANY_OPEN).fetchone() is not None:
                return False
            connection.execute(_INSERT, _row(request))
            return True

    def save(self, request: BackupRequest) -> None:
        with self._connection() as connection:
            connection.execute(_UPSERT, _row(request))

    def get(self, request_id: str) -> BackupRequest | None:
        with self._connection() as connection:
            row = connection.execute(_BY_ID, (request_id,)).fetchone()
        return None if row is None else _request(row)

    def take_next(self, now: datetime) -> BackupRequest | None:
        with self._connection() as connection, _transaction(connection):
            if connection.execute(_ANY_RUNNING).fetchone() is not None:
                return None
            row = connection.execute(_NEXT_PENDING).fetchone()
            if row is None:
                return None
            request = _request(row).started(now)
            connection.execute(_START, (text(now), request.id))
            return request

    def open_requests(self) -> Sequence[BackupRequest]:
        with self._connection() as connection:
            rows = connection.execute(_OPEN).fetchall()
        return [_request(row) for row in rows]

    def last_failure(self, since: datetime) -> BackupRequest | None:
        with self._connection() as connection:
            row = connection.execute(_LAST_FAILURE, (text(since),)).fetchone()
        return None if row is None else _request(row)

    def remove_finished_before(self, limit: datetime) -> int:
        with self._connection() as connection:
            return connection.execute(_REMOVE_FINISHED, (text(limit),)).rowcount

    def destination(self) -> Destination:
        with self._connection() as connection:
            return state_destination.read(connection)

    def save_destination(self, destination: Destination) -> None:
        with self._connection() as connection, _transaction(connection):
            state_destination.save(connection, destination)

    def record_upload(self, place: RemotePlace, key_fingerprint: str, at: datetime) -> None:
        with self._connection() as connection:
            state_destination.record_upload(connection, place, key_fingerprint, at)

    def record_upload_failure(
        self, place: RemotePlace, reason: FailureReason, at: datetime
    ) -> None:
        with self._connection() as connection:
            state_destination.record_failure(connection, place, reason, at)

    def record_remote_backups(self, place: RemotePlace, backup_ids: Collection[str]) -> None:
        with self._connection() as connection, _transaction(connection):
            state_destination.record_backups(connection, place, backup_ids)

    def remote_backups(self) -> Sequence[str]:
        with self._connection() as connection:
            return state_destination.backups(connection)

    def add_remote_deletions(self, names: Collection[str]) -> None:
        with self._connection() as connection, _transaction(connection):
            state_destination.add_deletions(connection, names)

    def remote_deletions(self) -> Sequence[str]:
        with self._connection() as connection:
            return state_destination.deletions(connection)

    def forget_remote_deletions(self, names: Collection[str]) -> None:
        with self._connection() as connection, _transaction(connection):
            state_destination.forget_deletions(connection, names)

    def beat(self, service: str, at: datetime) -> None:
        """El ultimo latido de ese servicio pasa a ser este (SYS-R003)."""
        with self._connection() as connection:
            connection.execute(_BEAT, (service, text(at)))

    def last_beat(self, service: str) -> datetime | None:
        """Sin crear nada: ni la carpeta, que sin el disco de las copias acabaria en otro disco, ni
        `estado.db`, que sin ella es que `copias` no ha arrancado nunca."""
        with _state_errors():
            if not self._path.is_file():
                if not self._path.parent.is_dir():
                    raise BackupFailedError(FailureReason.TARGET_UNAVAILABLE)
                return None
        with self._connection() as connection:
            row = connection.execute(_LAST_BEAT, (service,)).fetchone()
        return None if row is None else moment(str(row[0]))

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        """Una por operacion, sin transaccion abierta salvo la de `_transaction` (PERS-R001)."""
        with _state_errors():
            self._path.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(
                self._path, timeout=BUSY_TIMEOUT_MS / 1000, isolation_level=None
            )
            try:
                connection.execute("PRAGMA foreign_keys = ON")
                if not self._ready:
                    self._prepare(connection)
                yield connection
            finally:
                connection.close()

    def _prepare(self, connection: sqlite3.Connection) -> None:
        connection.execute("PRAGMA journal_mode = WAL")
        if _version(connection) < SCHEMA_VERSION:
            _upgrade(connection)
        self._ready = True


def _version(connection: sqlite3.Connection) -> int:
    (version,) = connection.execute("PRAGMA user_version").fetchone()
    return int(version)


def _upgrade(connection: sqlite3.Connection) -> None:
    """En una transaccion: si dos procesos la abren a la vez, el segundo ve lo del primero."""
    with _transaction(connection):
        version = _version(connection)
        for statements in _SCHEMA_STEPS[version:]:
            for statement in statements:
                connection.execute(statement)
        connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def _row(request: BackupRequest) -> Row:
    return (
        request.id,
        request.kind.value,
        request.backup_id,
        request.status.value,
        None if request.reason is None else request.reason.value,
        request.requested_by,
        text(request.requested_at),
        text_or_none(request.started_at),
        text_or_none(request.finished_at),
        request.previous_backup_id,
        int(request.replacing_database),
    )


def _request(row: Sequence[object]) -> BackupRequest:
    """Las columnas que no admiten nulos se leen como texto."""
    request_id, kind, backup_id, status, reason, requested_by, requested_at, started, finished = [
        None if value is None else str(value) for value in row[:9]
    ]
    previous_backup_id, replacing_database = row[9:]
    return BackupRequest(
        id=str(request_id),
        kind=RequestKind(str(kind)),
        backup_id=backup_id,
        status=RequestStatus(str(status)),
        reason=None if reason is None else FailureReason(reason),
        requested_by=requested_by,
        requested_at=moment(requested_at),
        started_at=None if started is None else moment(started),
        finished_at=None if finished is None else moment(finished),
        previous_backup_id=None if previous_backup_id is None else str(previous_backup_id),
        replacing_database=bool(replacing_database),
    )
