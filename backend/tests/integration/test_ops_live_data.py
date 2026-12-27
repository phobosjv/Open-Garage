"""Lo que restaurar pide al disco y a la base de datos, con ficheros reales y temporales."""

from __future__ import annotations

import errno
import hashlib
import io
import os
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
import sqlalchemy as sa
from identity_support import NOW
from ops_support import Install, sha
from structlog.testing import capture_logs

from app.container import Container
from app.contexts.ops.adapters.live_data import LocalStoredFiles, SqliteLiveDatabase
from app.contexts.ops.adapters.restoration_log import SqlInstallLog
from app.contexts.ops.domain.backup import BackupFailedError, BackupOrigin, FailureReason
from app.platform.migrations import head_revision
from app.shared.audit import AuditEntry
from app.shared.errors import ValidationError

# --- La base de datos principal


def _rows(database: Path) -> list[tuple[str]]:
    with closing(sqlite3.connect(database)) as db:
        return db.execute("SELECT id FROM document ORDER BY id").fetchall()


def test_it_is_replaced_whole_and_stays_in_wal(tmp_path: Path) -> None:
    install = Install(tmp_path)
    copy = tmp_path / "copia.db"
    live = SqliteLiveDatabase(install.database)
    live.copy_to(copy)
    install.write_to_database()

    with closing(sqlite3.connect(install.database)) as reader:
        reader.execute("SELECT 1").fetchone()
        live.replace_with(copy)

    assert _rows(install.database) == [("uno",)]
    with closing(sqlite3.connect(install.database)) as db:
        assert db.execute("PRAGMA journal_mode").fetchone() == ("wal",)


@pytest.mark.parametrize(
    ("revision", "known"),
    [(head_revision(), True), ("0001", True), ("9999", False), ("001", False), ("", False)],
)
def test_it_knows_the_revisions_of_this_version(tmp_path: Path, revision: str, known: bool) -> None:
    """Una que no conoce es de una version mas nueva (AC-206)."""
    assert SqliteLiveDatabase(tmp_path / "taller.db").knows_revision(revision) is known


def test_upgrading_uses_the_migrations_it_is_given(tmp_path: Path) -> None:
    upgraded: list[bool] = []
    SqliteLiveDatabase(tmp_path / "taller.db", lambda: upgraded.append(True)).upgrade()
    assert upgraded == [True]


def test_an_upgrade_that_fails_says_only_its_reason(tmp_path: Path) -> None:
    """AC-207. Del error, solo el tipo: su texto puede llevar datos."""

    def failing() -> None:
        raise sqlite3.OperationalError("table document_brand already exists: dato privado")

    with capture_logs() as logs, pytest.raises(BackupFailedError) as failed:
        SqliteLiveDatabase(tmp_path / "taller.db", failing).upgrade()

    assert failed.value.reason is FailureReason.MIGRATION_FAILED
    assert logs == [
        {"event": "restore_upgrade_failed", "log_level": "warning", "error": "OperationalError"}
    ]


def test_without_migrations_it_cannot_be_upgraded(tmp_path: Path) -> None:
    """Quien solo hace copias no la necesita."""
    with pytest.raises(BackupFailedError) as failed:
        SqliteLiveDatabase(tmp_path / "taller.db").upgrade()
    assert failed.value.reason is FailureReason.MIGRATION_FAILED


# --- Los contenidos guardados


def test_a_stored_content_is_opened_by_its_sha256(tmp_path: Path) -> None:
    install = Install(tmp_path)
    backup = install.take().run(BackupOrigin.DAILY, NOW)
    store = install.store()

    with store.open_content(sha(b"un manual inventado")) as content:
        assert content.read() == b"un manual inventado"
    expected = (tmp_path / "backups").resolve() / "copias" / backup.id / "base.db"
    assert store.database_of(backup.id) == expected


@pytest.mark.parametrize("wanted", [sha(b"no se guardo"), "../../taller.db"])
def test_a_content_that_is_not_there_is_damage(tmp_path: Path, wanted: str) -> None:
    with pytest.raises(BackupFailedError) as failed:
        Install(tmp_path).store().open_content(wanted)
    assert failed.value.reason is FailureReason.DAMAGED


# --- STORAGE_ROOT al restaurar


def test_a_file_is_put_whole_in_its_place(tmp_path: Path) -> None:
    files = LocalStoredFiles(tmp_path)
    (tmp_path / "ab").mkdir()
    (tmp_path / "ab" / "manual.pdf").write_bytes(b"el de ahora")

    files.put("ab/manual.pdf", io.BytesIO(b"el de la copia"), sha(b"el de la copia"))
    files.put("cd/nuevo.pdf", io.BytesIO(b"otro"), sha(b"otro"))

    assert (tmp_path / "ab" / "manual.pdf").read_bytes() == b"el de la copia"
    assert (tmp_path / "cd" / "nuevo.pdf").read_bytes() == b"otro"
    assert sorted(path.name for path in tmp_path.rglob("*") if path.is_file()) == [
        "manual.pdf",
        "nuevo.pdf",
    ]


def test_a_content_that_does_not_match_is_not_put(tmp_path: Path) -> None:
    files = LocalStoredFiles(tmp_path)
    (tmp_path / "manual.pdf").write_bytes(b"el de ahora")

    with pytest.raises(BackupFailedError) as failed:
        files.put("manual.pdf", io.BytesIO(b"cambiado"), hashlib.sha256(b"otro").hexdigest())

    assert failed.value.reason is FailureReason.DAMAGED
    assert [path.name for path in tmp_path.iterdir()] == ["manual.pdf"]
    assert (tmp_path / "manual.pdf").read_bytes() == b"el de ahora"


def test_a_path_outside_the_storage_is_refused(tmp_path: Path) -> None:
    """SEC-R008."""
    with pytest.raises(ValidationError):
        LocalStoredFiles(tmp_path / "almacen").put("../fuera.pdf", io.BytesIO(b"x"), sha(b"x"))
    assert not (tmp_path / "fuera.pdf").exists()


def _failing_disk(monkeypatch: pytest.MonkeyPatch, code: int) -> None:
    def failing(_descriptor: int) -> None:
        raise OSError(code, os.strerror(code))

    monkeypatch.setattr(os, "fsync", failing)


def test_a_full_disk_is_said(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _failing_disk(monkeypatch, errno.ENOSPC)

    with pytest.raises(BackupFailedError) as failed:
        LocalStoredFiles(tmp_path).put("manual.pdf", io.BytesIO(b"x"), sha(b"x"))

    assert failed.value.reason is FailureReason.STORAGE_FULL
    assert list(tmp_path.iterdir()) == []


def test_other_disk_errors_go_up_whole(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Como error inesperado, con su detalle para el registro del servidor."""
    _failing_disk(monkeypatch, errno.EIO)

    with pytest.raises(OSError) as failed:
        LocalStoredFiles(tmp_path).put("manual.pdf", io.BytesIO(b"x"), sha(b"x"))

    assert failed.value.errno == errno.EIO
    assert list(tmp_path.iterdir()) == []


def test_deleting_what_is_not_there_is_fine(tmp_path: Path) -> None:
    files = LocalStoredFiles(tmp_path)
    (tmp_path / "manual.pdf").write_bytes(b"x")

    files.delete("manual.pdf")
    files.delete("manual.pdf")

    assert list(tmp_path.iterdir()) == []


# --- audit_log


def test_the_restoration_is_recorded_in_the_main_database(container: Container) -> None:
    entry = AuditEntry("backup.restored", "20261222T100000Z-diaria", "cuenta-admin", None, NOW)

    SqlInstallLog(container.session_factory).record(entry)

    query = sa.text("SELECT action, target_id, actor_account_id, workshop_id FROM audit_log")
    with container.session_factory() as session:
        assert session.execute(query).all() == [
            ("backup.restored", "20261222T100000Z-diaria", "cuenta-admin", None)
        ]


def test_deleting_also_takes_away_what_a_cut_left_half_written(tmp_path: Path) -> None:
    """AC-108: el que se estaba poniendo cuando se fue la luz."""
    (tmp_path / "ab").mkdir()
    (tmp_path / "ab" / "manual.pdf.restaurando").write_bytes(b"a medias")

    LocalStoredFiles(tmp_path).delete("ab/manual.pdf")

    assert list((tmp_path / "ab").iterdir()) == []
