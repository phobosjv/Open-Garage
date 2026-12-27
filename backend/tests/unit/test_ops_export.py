"""La exportacion: su nombre, lo que ocupa y cuando caduca (OPS-R004, OPS-R013)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from app.contexts.ops.domain.backup import Backup, BackupOrigin, Manifest
from app.contexts.ops.domain.export import Export, export_bytes, export_file_name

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
