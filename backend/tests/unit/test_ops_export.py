"""La exportacion: su nombre, lo que ocupa, cuando caduca y como se importa (OPS-R004, OPS-R013)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from app.contexts.ops.domain.backup import Backup, BackupOrigin, Manifest
from app.contexts.ops.domain.export import (
    Export,
    export_bytes,
    export_file_name,
    imported_manifest,
    looks_encrypted,
)

MADRID = ZoneInfo("Europe/Madrid")
BACKUP = Backup(BackupOrigin.DAILY, datetime(2026, 12, 26, 2, 0, tzinfo=UTC))
SHA_A, SHA_B = "a" * 64, "b" * 64


def _manifest(files: dict[str, str], size: int) -> Manifest:
    return Manifest(
        backup=BACKUP, app_version="0.1.0", schema_revision="rev1", files=files, bytes=size
    )


def test_file_name_has_the_date_seen_in_the_list() -> None:
    """AC-006: la de la hora del servidor, como la etiqueta de la copia."""
    assert export_file_name(BACKUP, MADRID) == "open-garage-2026-12-26-0300.tar.bin"
    assert export_file_name(BACKUP, UTC) == "open-garage-2026-12-26-0200.tar.bin"


def test_size_counts_each_content_once_and_leaves_room_for_tar_and_encryption() -> None:
    """OPS-R004: mejor de mas que empezar algo que no cabe."""
    empty = export_bytes(_manifest({}, 0))
    one = export_bytes(_manifest({"a.pdf": SHA_A}, 0))
    repeated = export_bytes(_manifest({"a.pdf": SHA_A, "copia.pdf": SHA_A}, 0))
    two = export_bytes(_manifest({"a.pdf": SHA_A, "b.pdf": SHA_B}, 0))

    assert empty > 0
    assert one == repeated < two
    big = 100 * 1024**2
    assert export_bytes(_manifest({}, big)) > big + empty


def test_export_lasts_a_day() -> None:
    """OPS-R013."""
    finished = datetime(2026, 12, 26, 9, 0, tzinfo=UTC)
    export = Export(BACKUP, 1024, finished)

    assert export.expires_at == finished + timedelta(hours=24)
    assert not export.is_expired(finished + timedelta(hours=23, minutes=59))
    assert export.is_expired(finished + timedelta(hours=24))


def test_only_what_starts_like_rclone_looks_encrypted() -> None:
    """AC-209: lo demas se rechaza antes de escribirlo."""
    assert looks_encrypted(b"RCLONE\x00\x00" + b"lo que sigue")
    assert not looks_encrypted(b"RCLONE\x00")
    assert not looks_encrypted(b"%PDF-1.7 un documento inventado")
    assert not looks_encrypted(b"")


def test_an_imported_backup_is_dated_when_imported_and_keeps_its_contents() -> None:
    """AC-008: caduca a los 2 dias de importarla, y trae lo mismo que la original."""
    original = _manifest({"a.pdf": SHA_A}, 1234)
    now = datetime(2026, 12, 28, 9, 30, 15, 250, tzinfo=UTC)

    imported = imported_manifest(original, now)

    assert imported.backup == Backup(BackupOrigin.IMPORTED, now)
    assert imported.backup.id == "20261228T093015Z-importada"
    assert imported.backup.expires_at == now.replace(microsecond=0) + timedelta(days=2)
    assert (imported.files, imported.bytes) == (original.files, original.bytes)
    assert (imported.app_version, imported.schema_revision) == ("0.1.0", "rev1")
