"""La instalacion de prueba de las copias: base de datos, almacen y copias, reales y temporales."""

from __future__ import annotations

import hashlib
import sqlite3
from contextlib import closing
from pathlib import Path

from app.contexts.ops.adapters.backup_folder import LocalBackupStore
from app.contexts.ops.adapters.live_data import LocalSourceFiles, SqliteLiveDatabase
from app.contexts.ops.application.taking import TakeBackup
from app.contexts.ops.domain.backup import MIN_FREE_BYTES

FILES = {"ab/cd/manual.pdf": b"un manual inventado", "fotos/coche.jpg": b"una foto inventada"}


def sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


class Install:
    """Una instalacion de prueba: su base de datos, su almacen y sus copias."""

    def __init__(self, root: Path) -> None:
        self.database = root / "taller.db"
        self.storage = root / "storage"
        self.backups = root / "backups"
        with closing(sqlite3.connect(self.database)) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("CREATE TABLE alembic_version (version_num TEXT)")
            connection.execute("INSERT INTO alembic_version VALUES ('rev1')")
            connection.execute("CREATE TABLE document (id TEXT)")
            connection.execute("INSERT INTO document VALUES ('uno')")
            connection.commit()
        for path, content in FILES.items():
            self.put(path, content)

    def put(self, path: str, content: bytes) -> None:
        target = self.storage / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)

    def write_to_database(self) -> None:
        with closing(sqlite3.connect(self.database, timeout=0.2)) as connection:
            connection.execute("INSERT INTO document VALUES ('otro')")
            connection.commit()

    def store(self, free: int = 10 * MIN_FREE_BYTES) -> LocalBackupStore:
        return LocalBackupStore(self.backups, disk_free=lambda _path: free)

    def take(
        self,
        store: LocalBackupStore | None = None,
        database: SqliteLiveDatabase | None = None,
        files: LocalSourceFiles | None = None,
    ) -> TakeBackup:
        return TakeBackup(
            store or self.store(),
            database or SqliteLiveDatabase(self.database),
            files or LocalSourceFiles(self.storage),
            "0.1.0",
        )

    def contents(self) -> list[Path]:
        return sorted(path for path in (self.backups / "ficheros").rglob("*") if path.is_file())

    def unfinished(self) -> list[Path]:
        return list((self.backups / "haciendose").glob("*"))
