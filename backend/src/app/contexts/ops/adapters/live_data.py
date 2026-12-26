"""La base de datos principal y STORAGE_ROOT, como los lee una copia. Ninguno se modifica."""

from __future__ import annotations

import hashlib
import os
import sqlite3
from collections.abc import Collection, Sequence
from contextlib import AbstractContextManager, closing
from pathlib import Path
from typing import BinaryIO

from app.contexts.ops.domain.backup import BackupFailedError, FailureReason
from app.contexts.ops.ports.backups import SourceFile
from app.platform.db import BUSY_TIMEOUT_MS
from app.platform.filestore import FileStore

_CHUNK_BYTES = 1024 * 1024


def _connect(database: Path, mode: str) -> sqlite3.Connection:
    """Por su URI: con `mode` no se crea una base vacia si no existe."""
    uri = f"{database.resolve().as_uri()}?mode={mode}"
    return sqlite3.connect(uri, uri=True, timeout=BUSY_TIMEOUT_MS / 1000)


def _sync(path: Path) -> None:
    # Para escribir: Windows no deja sincronizar un fichero abierto solo para leer.
    with path.open("r+b") as written:
        os.fsync(written.fileno())


class SqliteLiveDatabase:
    def __init__(self, database_path: Path) -> None:
        self._path = database_path

    def size(self) -> int:
        wal = self._path.with_name(f"{self._path.name}-wal")
        return sum(each.stat().st_size for each in (self._path, wal) if each.exists())

    def copy_to(self, target: Path) -> int:
        """Con la copia de SQLite: en modo WAL no impide escribir a nadie."""
        with (
            closing(_connect(self._path, "rw")) as source,
            closing(sqlite3.connect(target)) as copy,
        ):
            source.backup(copy)
            # Un solo fichero, sin WAL al lado: se abre en cualquier sitio, tambien sin escribir.
            copy.execute("PRAGMA journal_mode=DELETE")
        _sync(target)
        return target.stat().st_size

    def schema_revision(self, database: Path) -> str:
        try:
            with closing(_connect(database, "ro")) as connection:
                row = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        except sqlite3.DatabaseError as error:
            raise BackupFailedError(FailureReason.DAMAGED) from error
        if row is None:
            raise BackupFailedError(FailureReason.DAMAGED)
        return str(row[0])

    def is_sound(self, database: Path) -> bool:
        try:
            with closing(_connect(database, "ro")) as connection:
                rows = connection.execute("PRAGMA integrity_check").fetchall()
        except sqlite3.DatabaseError:
            return False
        return rows == [("ok",)]


class LocalSourceFiles:
    def __init__(self, storage_root: Path) -> None:
        self._root = storage_root.resolve()
        self._store = FileStore(storage_root)

    def scan(self, known: Collection[SourceFile]) -> Sequence[SourceFile]:
        before = {each.path: each for each in known}
        if not self._root.is_dir():
            return []
        found: list[SourceFile] = []
        for path in sorted(self._root.rglob("*")):
            if path.is_symlink() or not path.is_file():
                continue
            relative = path.relative_to(self._root).as_posix()
            described = self._describe(path, before.get(relative))
            if described is not None:
                found.append(described)
        return found

    def open(self, path: str) -> AbstractContextManager[BinaryIO]:
        return self._store.resolve(path).open("rb")

    def _describe(self, path: Path, before: SourceFile | None) -> SourceFile | None:
        """None si se ha borrado mientras se recorria."""
        try:
            stat = path.stat()
            if before and (before.size, before.changed_ns) == (stat.st_size, stat.st_mtime_ns):
                return before
            relative = path.relative_to(self._root).as_posix()
            return SourceFile(relative, _sha256_of(path), stat.st_size, stat.st_mtime_ns)
        except FileNotFoundError:
            return None


def _sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as content:
        for chunk in iter(lambda: content.read(_CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.hexdigest()
