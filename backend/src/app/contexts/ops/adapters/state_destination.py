"""`estado.db`: el destino, lo que hay en el y lo que falta por borrar alli (ADR-0025, OPS-R006).

Lo usa SqliteOpsState, que abre la conexion y la transaccion. Aqui, solo las tablas
`destination`, `remote_backup` y `remote_deletion`, y como se escriben las fechas.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Collection, Sequence
from datetime import UTC, datetime

from app.contexts.ops.domain.backup import FailureReason
from app.contexts.ops.domain.destination import Destination, DestinationKind, RemotePlace

# Asi ordenan igual como texto que como fechas.
_MOMENT = "%Y-%m-%dT%H:%M:%S.%fZ"

_DESTINATION = """
SELECT connected, kind, host, path, key_fingerprint, last_upload_at, last_failure_at,
    last_failure_reason
FROM destination WHERE id = 1
"""
_SAVE_DESTINATION = """
INSERT INTO destination (
    id, connected, kind, host, path, key_fingerprint, last_upload_at, last_failure_at,
    last_failure_reason
) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT (id) DO UPDATE SET
    connected = excluded.connected, kind = excluded.kind, host = excluded.host,
    path = excluded.path, key_fingerprint = excluded.key_fingerprint,
    last_upload_at = excluded.last_upload_at, last_failure_at = excluded.last_failure_at,
    last_failure_reason = excluded.last_failure_reason
"""
# Solo si sigue siendo el mismo destino: se pudo desconectar o cambiar mientras se subia.
_RECORD_UPLOAD = """
UPDATE destination SET key_fingerprint = ?, last_upload_at = ?
WHERE id = 1 AND connected = 1 AND kind = ? AND host = ? AND path = ?
"""
_RECORD_FAILURE = """
UPDATE destination SET last_failure_at = ?, last_failure_reason = ?
WHERE id = 1 AND connected = 1 AND kind = ? AND host = ? AND path = ?
"""
_SAME_PLACE = """
SELECT 1 FROM destination WHERE id = 1 AND connected = 1 AND kind = ? AND host = ? AND path = ?
"""
_CLEAR_BACKUPS = "DELETE FROM remote_backup"
_ADD_BACKUP = "INSERT OR IGNORE INTO remote_backup (id) VALUES (?)"
# Los nombres empiezan por la fecha y la hora: asi, la mas reciente primero.
_BACKUPS = "SELECT id FROM remote_backup ORDER BY id DESC"
_ADD_DELETION = "INSERT OR IGNORE INTO remote_deletion (name) VALUES (?)"
_DELETIONS = "SELECT name FROM remote_deletion ORDER BY name"
_FORGET_DELETION = "DELETE FROM remote_deletion WHERE name = ?"

Row = Sequence[str | int | None]


def text(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime(_MOMENT)


def text_or_none(moment: datetime | None) -> str | None:
    return None if moment is None else text(moment)


def moment(value: str | None) -> datetime:
    return datetime.strptime(str(value), _MOMENT).replace(tzinfo=UTC)


def read(connection: sqlite3.Connection) -> Destination:
    row = connection.execute(_DESTINATION).fetchone()
    return Destination() if row is None else _destination(row)


def save(connection: sqlite3.Connection, destination: Destination) -> None:
    """Lo que se sabia de lo que hay alli se olvida: es de otro destino, o de ninguno."""
    connection.execute(_SAVE_DESTINATION, _destination_row(destination))
    connection.execute(_CLEAR_BACKUPS)


def record_upload(
    connection: sqlite3.Connection, place: RemotePlace, key_fingerprint: str, at: datetime
) -> None:
    connection.execute(_RECORD_UPLOAD, (key_fingerprint, text(at), *_place(place)))


def record_failure(
    connection: sqlite3.Connection, place: RemotePlace, reason: FailureReason, at: datetime
) -> None:
    connection.execute(_RECORD_FAILURE, (text(at), reason.value, *_place(place)))


def record_backups(
    connection: sqlite3.Connection, place: RemotePlace, backup_ids: Collection[str]
) -> None:
    """En lugar de las de antes, solo si sigue siendo el mismo destino."""
    if connection.execute(_SAME_PLACE, _place(place)).fetchone() is None:
        return
    connection.execute(_CLEAR_BACKUPS)
    connection.executemany(_ADD_BACKUP, [(backup_id,) for backup_id in backup_ids])


def backups(connection: sqlite3.Connection) -> Sequence[str]:
    return [str(backup_id) for (backup_id,) in connection.execute(_BACKUPS).fetchall()]


def add_deletions(connection: sqlite3.Connection, names: Collection[str]) -> None:
    connection.executemany(_ADD_DELETION, [(name,) for name in names])


def deletions(connection: sqlite3.Connection) -> Sequence[str]:
    return [str(name) for (name,) in connection.execute(_DELETIONS).fetchall()]


def forget_deletions(connection: sqlite3.Connection, names: Collection[str]) -> None:
    connection.executemany(_FORGET_DELETION, [(name,) for name in names])


def _place(place: RemotePlace) -> tuple[str, str, str]:
    return place.kind.value, place.host, place.path


def _destination_row(destination: Destination) -> Row:
    place = destination.place
    reason = destination.last_failure_reason
    return (
        int(destination.connected),
        None if place is None else place.kind.value,
        None if place is None else place.host,
        None if place is None else place.path,
        destination.key_fingerprint,
        text_or_none(destination.last_upload_at),
        text_or_none(destination.last_failure_at),
        None if reason is None else reason.value,
    )


def _destination(row: Sequence[object]) -> Destination:
    """Sin conectar, no tiene sitio aunque quede algo apuntado."""
    connected = bool(row[0])
    kind, host, path, fingerprint, uploaded, failed, reason = [
        None if value is None else str(value) for value in row[1:]
    ]
    place = None
    if connected and kind is not None:
        place = RemotePlace(DestinationKind(kind), str(host), str(path))
    return Destination(
        place=place,
        key_fingerprint=fingerprint,
        last_upload_at=None if uploaded is None else moment(uploaded),
        last_failure_at=None if failed is None else moment(failed),
        last_failure_reason=None if reason is None else FailureReason(reason),
    )
