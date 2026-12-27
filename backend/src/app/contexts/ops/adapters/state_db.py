"""`estado.db`: los encargos de las copias, junto a ellas (OPS-R011, ops_contracts.md).

No pasa por Alembic, que lleva solo la base principal: sus tablas las crea este adaptador al
abrirla, y `user_version` dice que version del esquema tiene (excepcion de PERS-R004).
"""

from __future__ import annotations

import errno
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from app.contexts.ops.domain.backup import BackupFailedError, FailureReason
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

# Asi ordenan igual como texto que como fechas.
_MOMENT = "%Y-%m-%dT%H:%M:%S.%fZ"
_UNREACHABLE = {
    sqlite3.SQLITE_CANTOPEN,
    sqlite3.SQLITE_IOERR,
    sqlite3.SQLITE_READONLY,
    sqlite3.SQLITE_PERM,
}

Row = Sequence[str | int | None]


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
            connection.execute(_START, (_text(now), request.id))
            return request

    def open_requests(self) -> Sequence[BackupRequest]:
        with self._connection() as connection:
            rows = connection.execute(_OPEN).fetchall()
        return [_request(row) for row in rows]

    def last_failure(self, since: datetime) -> BackupRequest | None:
        with self._connection() as connection:
            row = connection.execute(_LAST_FAILURE, (_text(since),)).fetchone()
        return None if row is None else _request(row)

    def remove_finished_before(self, limit: datetime) -> int:
        with self._connection() as connection:
            return connection.execute(_REMOVE_FINISHED, (_text(limit),)).rowcount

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


def _text(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime(_MOMENT)


def _text_or_none(moment: datetime | None) -> str | None:
    return None if moment is None else _text(moment)


def _moment(text: str | None) -> datetime:
    return datetime.strptime(str(text), _MOMENT).replace(tzinfo=UTC)


def _row(request: BackupRequest) -> Row:
    return (
        request.id,
        request.kind.value,
        request.backup_id,
        request.status.value,
        None if request.reason is None else request.reason.value,
        request.requested_by,
        _text(request.requested_at),
        _text_or_none(request.started_at),
        _text_or_none(request.finished_at),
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
        requested_at=_moment(requested_at),
        started_at=None if started is None else _moment(started),
        finished_at=None if finished is None else _moment(finished),
        previous_backup_id=None if previous_backup_id is None else str(previous_backup_id),
        replacing_database=bool(replacing_database),
    )
