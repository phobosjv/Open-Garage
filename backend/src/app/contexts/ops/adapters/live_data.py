"""La base de datos principal y STORAGE_ROOT: los lee una copia, y los sustituye restaurarla."""

from __future__ import annotations

import errno
import hashlib
import os
import sqlite3
from collections.abc import Callable, Collection, Iterator, Sequence
from contextlib import AbstractContextManager, closing, contextmanager
from pathlib import Path
from typing import BinaryIO

from alembic.script import ScriptDirectory

from app.contexts.ops.domain.backup import BackupFailedError, FailureReason
from app.contexts.ops.ports.backups import SourceFile
from app.platform.db import BUSY_TIMEOUT_MS
from app.platform.filestore import FileStore
from app.platform.logging import get_logger
from app.platform.migrations import ALEMBIC_DIR

_CHUNK_BYTES = 1024 * 1024


def _connect(database: Path, mode: str) -> sqlite3.Connection:
    """Por su URI: con `mode` no se crea una base vacia si no existe."""
    uri = f"{database.resolve().as_uri()}?mode={mode}"
    return sqlite3.connect(uri, uri=True, timeout=BUSY_TIMEOUT_MS / 1000)


def _sync(path: Path) -> None:
    # Para escribir: Windows no deja sincronizar un fichero abierto solo para leer.
    with path.open("r+b") as written:
        os.fsync(written.fileno())


def _no_upgrade() -> object:
    raise NotImplementedError("Sin migraciones no se puede restaurar")


class SqliteLiveDatabase:
    def __init__(
        self,
        database_path: Path,
        upgrade: Callable[[], object] = _no_upgrade,
        scripts: Path = ALEMBIC_DIR,
    ) -> None:
        """`upgrade`: la migracion de la aplicacion. Solo la necesita quien restaura."""
        self._path = database_path
        self._upgrade = upgrade
        self._scripts = scripts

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

    def knows_revision(self, revision: str) -> bool:
        """Exacta: Alembic tambien acepta el principio de una, y «001» seria la 0010."""
        scripts = ScriptDirectory(str(self._scripts)).walk_revisions()
        return revision in {script.revision for script in scripts}

    def replace_with(self, source: Path) -> None:
        """De una vez: o queda la de antes o la nueva. Sigue en modo WAL (PERS-R001)."""
        with closing(_connect(source, "ro")) as copy, closing(_connect(self._path, "rw")) as live:
            # Que la sustitucion este en el disco antes de seguir, aunque se vaya la luz.
            live.execute("PRAGMA synchronous=FULL")
            copy.backup(live)

    def upgrade(self) -> None:
        try:
            self._upgrade()
        except Exception as error:
            # Solo el tipo: el texto de un error de SQL puede llevar datos.
            get_logger("backups").warning("restore_upgrade_failed", error=type(error).__name__)
            raise BackupFailedError(FailureReason.MIGRATION_FAILED) from error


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


class LocalStoredFiles:
    """STORAGE_ROOT al restaurar. Toda ruta se valida contra el (SEC-R008)."""

    def __init__(self, storage_root: Path) -> None:
        self._store = FileStore(storage_root)

    def put(self, path: str, content: BinaryIO, sha256: str) -> None:
        target = self._store.resolve(path)
        partial = _partial(target)
        try:
            with _storage_errors():
                target.parent.mkdir(parents=True, exist_ok=True)
                if _write_counting(partial, content) != sha256:
                    raise BackupFailedError(FailureReason.DAMAGED)
                partial.replace(target)
                _save_names(target.parent)
        finally:
            partial.unlink(missing_ok=True)

    def delete(self, path: str) -> None:
        """Tambien el que dejo a medias un corte mientras se ponia."""
        with _storage_errors():
            self._store.delete(path)
            _partial(self._store.resolve(path)).unlink(missing_ok=True)


def _partial(target: Path) -> Path:
    """Donde se escribe antes de ponerlo en su ruta."""
    return target.with_name(f"{target.name}.restaurando")


@contextmanager
def _storage_errors() -> Iterator[None]:
    """El disco lleno se dice. Lo demas sigue como error inesperado."""
    try:
        yield
    except OSError as error:
        if error.errno != errno.ENOSPC:
            raise
        raise BackupFailedError(FailureReason.STORAGE_FULL) from error


def _write_counting(target: Path, content: BinaryIO) -> str:
    """Lo escribe en el disco y devuelve el sha256 de lo escrito."""
    digest = hashlib.sha256()
    with target.open("wb") as written:
        for chunk in iter(lambda: content.read(_CHUNK_BYTES), b""):
            digest.update(chunk)
            written.write(chunk)
        written.flush()
        os.fsync(written.fileno())
    return digest.hexdigest()


def _save_names(folder: Path) -> None:
    """El nombre de un fichero lo guarda su carpeta. Windows no lo permite: alli se desarrolla."""
    if os.name != "posix":
        return
    descriptor = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as content:
        for chunk in iter(lambda: content.read(_CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.hexdigest()
