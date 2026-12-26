"""Hacer una copia, con SQLite y carpetas reales (TEST-R004).

AC-001, AC-002, AC-106, AC-201 y AC-202.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from contextlib import AbstractContextManager, closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import BinaryIO

import pytest

from app.contexts.ops.adapters.backup_folder import LocalBackupStore
from app.contexts.ops.adapters.live_data import LocalSourceFiles, SqliteLiveDatabase
from app.contexts.ops.application.taking import TakeBackup
from app.contexts.ops.domain.backup import (
    MIN_FREE_BYTES,
    BackupFailedError,
    BackupOrigin,
    FailureReason,
)

NOW = datetime(2026, 12, 26, 2, 0, tzinfo=UTC)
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


class CountingFiles(LocalSourceFiles):
    def __init__(self, storage: Path) -> None:
        super().__init__(storage)
        self.opened: list[str] = []

    def open(self, path: str) -> AbstractContextManager[BinaryIO]:
        self.opened.append(path)
        return super().open(path)


@pytest.fixture
def install(tmp_path: Path) -> Install:
    return Install(tmp_path)


def test_backup_has_a_sound_database_and_every_file(install: Install) -> None:
    """AC-001."""
    store = install.store()
    backup = install.take(store).run(BackupOrigin.DAILY, NOW)

    assert store.list() == [backup]
    assert backup.id == "20261226T020000Z-diaria"
    manifest = store.manifest(backup.id)
    assert manifest.backup == backup
    assert manifest.files == {path: sha(content) for path, content in FILES.items()}
    assert manifest.schema_revision == "rev1"
    assert manifest.app_version == "0.1.0"
    for content in FILES.values():
        stored = install.backups / "ficheros" / sha(content)[:2] / sha(content)[2:4] / sha(content)
        assert stored.read_bytes() == content

    copy = install.backups / "copias" / backup.id / "base.db"
    with closing(sqlite3.connect(copy)) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert connection.execute("PRAGMA journal_mode").fetchone() == ("delete",)
        assert connection.execute("SELECT id FROM document").fetchall() == [("uno",)]
    assert manifest.bytes == copy.stat().st_size + sum(len(c) for c in FILES.values())
    assert install.unfinished() == []


def test_nobody_waits_while_files_are_copied(install: Install) -> None:
    """AC-001: ninguna transaccion abierta mientras se copian ficheros (PERS-R002)."""

    class WritingFiles(LocalSourceFiles):
        def open(self, path: str) -> AbstractContextManager[BinaryIO]:
            install.write_to_database()
            return super().open(path)

    install.take(files=WritingFiles(install.storage)).run(BackupOrigin.DAILY, NOW)


def test_second_backup_copies_nothing_again(install: Install) -> None:
    """AC-002."""
    files = CountingFiles(install.storage)
    store = install.store()
    first = install.take(store, files=files).run(BackupOrigin.DAILY, NOW)
    contents = install.contents()
    files.opened.clear()

    second = install.take(store, files=files).run(BackupOrigin.DAILY, NOW + timedelta(days=1))

    assert files.opened == []
    assert install.contents() == contents
    assert store.manifest(second.id).files == store.manifest(first.id).files


def test_same_content_in_two_places_is_kept_once(install: Install) -> None:
    install.put("copia/manual.pdf", FILES["ab/cd/manual.pdf"])
    install.take().run(BackupOrigin.DAILY, NOW)
    assert len(install.contents()) == len(FILES)


def test_file_replaced_in_the_same_place_keeps_each_version(install: Install) -> None:
    """AC-106: cada copia tiene la version que habia al hacerla."""
    store = install.store()
    first = install.take(store).run(BackupOrigin.DAILY, NOW)
    path = install.storage / "fotos" / "coche.jpg"
    path.write_bytes(b"la misma foto, rehecha")
    os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 1_000_000_000))

    second = install.take(store).run(BackupOrigin.MANUAL, NOW + timedelta(hours=1))

    assert store.manifest(first.id).files["fotos/coche.jpg"] == sha(FILES["fotos/coche.jpg"])
    assert store.manifest(second.id).files["fotos/coche.jpg"] == sha(b"la misma foto, rehecha")
    assert len(install.contents()) == len(FILES) + 1


def test_file_saved_while_copying_the_database_is_in_the_backup(install: Install) -> None:
    """Se sube un documento a mitad: la base lo tiene, y su fichero tambien esta."""

    class UploadDuringCopy(SqliteLiveDatabase):
        def copy_to(self, target: Path) -> int:
            install.put("nuevo/subido.pdf", b"subido a mitad")
            return super().copy_to(target)

    store = install.store()
    database = UploadDuringCopy(install.database)
    backup = install.take(store, database=database).run(BackupOrigin.DAILY, NOW)
    assert store.manifest(backup.id).files["nuevo/subido.pdf"] == sha(b"subido a mitad")


def test_file_deleted_after_being_copied_stays_in_the_backup(install: Install) -> None:
    """Se elimina un documento a mitad: la base aun lo tenia, y su fichero sigue en la copia."""

    class DeleteDuringCopy(SqliteLiveDatabase):
        def copy_to(self, target: Path) -> int:
            (install.storage / "fotos" / "coche.jpg").unlink()
            return super().copy_to(target)

    store = install.store()
    database = DeleteDuringCopy(install.database)
    backup = install.take(store, database=database).run(BackupOrigin.DAILY, NOW)
    assert "fotos/coche.jpg" in store.manifest(backup.id).files


def test_file_gone_before_copying_it_is_left_out(install: Install) -> None:
    class GoneBeforeOpening(LocalSourceFiles):
        def open(self, path: str) -> AbstractContextManager[BinaryIO]:
            if path == "fotos/coche.jpg":
                (install.storage / path).unlink(missing_ok=True)
            return super().open(path)

    store = install.store()
    files = GoneBeforeOpening(install.storage)
    backup = install.take(store, files=files).run(BackupOrigin.DAILY, NOW)
    assert list(store.manifest(backup.id).files) == ["ab/cd/manual.pdf"]


def test_no_room_writes_nothing(install: Install) -> None:
    """AC-201: lo que falta por copiar, mas 2 GB."""
    database_bytes = SqliteLiveDatabase(install.database).size()
    needed = MIN_FREE_BYTES + database_bytes + sum(len(c) for c in FILES.values())
    store = install.store(free=needed - 1)

    with pytest.raises(BackupFailedError) as failure:
        install.take(store).run(BackupOrigin.DAILY, NOW)

    assert failure.value.reason is FailureReason.STORAGE_FULL
    assert sorted(path.name for path in install.backups.iterdir()) == []
    install.take(install.store(free=needed)).run(BackupOrigin.DAILY, NOW)


def test_target_that_cannot_be_written(install: Install) -> None:
    """AC-202: por ejemplo, el disco no esta montado."""
    install.backups.write_bytes(b"no es una carpeta")
    with pytest.raises(BackupFailedError) as failure:
        install.take().run(BackupOrigin.DAILY, NOW)
    assert failure.value.reason is FailureReason.TARGET_UNAVAILABLE


def test_a_failure_leaves_nothing_half_done(install: Install) -> None:
    """OPS-R003: una copia que no termina no aparece."""

    class Broken(LocalSourceFiles):
        def open(self, path: str) -> AbstractContextManager[BinaryIO]:
            if path == "fotos/coche.jpg":
                raise RuntimeError("se corta")
            return super().open(path)

    store = install.store()
    with pytest.raises(RuntimeError):
        install.take(store, files=Broken(install.storage)).run(BackupOrigin.DAILY, NOW)
    assert store.list() == []
    assert install.unfinished() == []


def test_unsound_copy_is_not_kept(install: Install) -> None:
    class Unsound(SqliteLiveDatabase):
        def is_sound(self, database: Path) -> bool:
            return False

    store = install.store()
    with pytest.raises(BackupFailedError) as failure:
        install.take(store, database=Unsound(install.database)).run(BackupOrigin.DAILY, NOW)
    assert failure.value.reason is FailureReason.DAMAGED
    assert store.list() == []


def test_database_without_revision_is_damaged(install: Install) -> None:
    with closing(sqlite3.connect(install.database)) as connection:
        connection.execute("DROP TABLE alembic_version")
    with pytest.raises(BackupFailedError) as failure:
        install.take().run(BackupOrigin.DAILY, NOW)
    assert failure.value.reason is FailureReason.DAMAGED


def test_empty_revision_table_is_damaged(install: Install, tmp_path: Path) -> None:
    with closing(sqlite3.connect(install.database)) as connection:
        connection.execute("DELETE FROM alembic_version")
        connection.commit()
    with pytest.raises(BackupFailedError) as failure:
        SqliteLiveDatabase(install.database).schema_revision(install.database)
    assert failure.value.reason is FailureReason.DAMAGED
    assert SqliteLiveDatabase(install.database).is_sound(tmp_path / "no-existe.db") is False


def test_two_backups_in_the_same_second_have_different_names(install: Install) -> None:
    store = install.store()
    first = install.take(store).run(BackupOrigin.MANUAL, NOW)
    second = install.take(store).run(BackupOrigin.MANUAL, NOW)
    assert second.created_at == first.created_at + timedelta(seconds=1)
    assert store.list() == [first, second]


def test_only_backups_are_listed(install: Install) -> None:
    store = install.store()
    backup = install.take(store).run(BackupOrigin.DAILY, NOW)
    (install.backups / "copias" / "otra-cosa").mkdir()
    (install.backups / "copias" / "20261227T020000Z-diaria").write_bytes(b"")
    assert store.list() == [backup]


def test_no_storage_yet(install: Install) -> None:
    files = LocalSourceFiles(install.storage / "no-existe")
    store = install.store()
    backup = install.take(store, files=files).run(BackupOrigin.DAILY, NOW)
    assert store.manifest(backup.id).files == {}


@pytest.mark.parametrize(
    "change",
    [
        {"format": 2},
        {"files": {"../fuera.pdf": "a" * 64}},
        {"files": {"/fuera.pdf": "a" * 64}},
        {"files": {"dentro.pdf": "no-es-un-sha256"}},
        {"files": ["no", "es", "una", "lista"]},
        {"id": "otra-cosa"},
        {"bytes": "muchos"},
    ],
)
def test_damaged_listing(install: Install, change: dict[str, object]) -> None:
    store = install.store()
    backup = install.take(store).run(BackupOrigin.DAILY, NOW)
    listing = install.backups / "copias" / backup.id / "lista.json"
    listing.write_text(json.dumps({**json.loads(listing.read_text()), **change}))
    with pytest.raises(BackupFailedError) as failure:
        store.manifest(backup.id)
    assert failure.value.reason is FailureReason.DAMAGED
