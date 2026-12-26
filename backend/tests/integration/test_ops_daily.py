"""La copia diaria y la rotacion, con carpetas reales (TEST-R004).

AC-001, AC-101, AC-104, AC-107 y OPS-R012.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from ops_support import FILES, Install, sha

from app.contexts.ops.adapters.backup_folder import LocalBackupStore
from app.contexts.ops.adapters.state_db import SqliteOpsState
from app.contexts.ops.application.daily import RETRY_AFTER, DailyBackups
from app.contexts.ops.application.rotation import RotateBackups
from app.contexts.ops.domain.backup import (
    MIN_FREE_BYTES,
    Backup,
    BackupFailedError,
    BackupOrigin,
    FailureReason,
)
from app.contexts.ops.domain.schedule import DailySchedule
from app.shared.clock import utc_now

# El dia 1 a la hora de la copia. Aqui el servidor esta en UTC y la copia es a las 2:00.
DAY_1 = datetime(2026, 12, 1, 2, 0, tzinfo=UTC)


@pytest.fixture
def install(tmp_path: Path) -> Install:
    return Install(tmp_path)


def at(day: int, hours: float = 0) -> datetime:
    return DAY_1 + timedelta(days=day - 1, hours=hours)


def daily(install: Install, store: LocalBackupStore) -> DailyBackups:
    schedule = DailySchedule(hour=2, zone=UTC)
    state = SqliteOpsState(install.backups)
    return DailyBackups(
        schedule, store, install.take(store), RotateBackups(store, UTC), state, utc_now
    )


def days_kept(store: LocalBackupStore) -> list[int]:
    return [(backup.created_at - DAY_1).days + 1 for backup in store.list()]


def test_daily_backup_waits_for_its_hour(install: Install) -> None:
    store = install.store()
    backups = daily(install, store)

    assert backups.run_if_due(at(1, hours=-0.5)) is None
    done = backups.run_if_due(at(1))
    assert done is not None
    assert done.origin is BackupOrigin.DAILY
    assert backups.run_if_due(at(1, hours=5)) is None
    assert store.list() == [done]


def test_a_manual_backup_does_not_count_as_the_daily(install: Install) -> None:
    store = install.store()
    install.take(store).run(BackupOrigin.MANUAL, at(1, hours=-1))
    assert daily(install, store).run_if_due(at(1)) is not None


def test_two_weeks_with_real_folders(install: Install) -> None:
    """AC-101 y AC-104: rota tras cada copia, y quita lo que ya no usa ninguna."""
    store = install.store()
    backups = daily(install, store)
    for day in range(1, 16):
        install.put("fotos/coche.jpg", f"la foto del dia {day}".encode())
        assert backups.run_if_due(at(day)) is not None

    assert days_kept(store) == [8, 9, 10, 11, 12, 13, 14, 15]
    kept_photos = {f"la foto del dia {day}".encode() for day in range(8, 16)}
    expected = {sha(photo) for photo in kept_photos} | {sha(FILES["ab/cd/manual.pdf"])}
    assert {path.name for path in install.contents()} == expected
    assert install.unfinished() == []


def test_a_failed_daily_waits_an_hour(install: Install) -> None:
    """OPS-R012: un disco lleno no hace intentarlo cada minuto."""
    store = install.store(free=MIN_FREE_BYTES)
    backups = daily(install, store)

    with pytest.raises(BackupFailedError) as failure:
        backups.run_if_due(at(1))
    assert failure.value.reason is FailureReason.STORAGE_FULL
    assert backups.run_if_due(at(1) + RETRY_AFTER - timedelta(seconds=1)) is None
    with pytest.raises(BackupFailedError):
        backups.run_if_due(at(1) + RETRY_AFTER)


def test_after_a_failure_it_goes_back_to_normal(install: Install) -> None:
    space = {"free": MIN_FREE_BYTES}
    store = LocalBackupStore(install.backups, disk_free=lambda _path: space["free"])
    backups = daily(install, store)
    with pytest.raises(BackupFailedError):
        backups.run_if_due(at(1))

    space["free"] = 10 * MIN_FREE_BYTES
    assert backups.run_if_due(at(1) + RETRY_AFTER) is not None
    assert backups.run_if_due(at(2)) is not None


def test_what_a_cut_left_is_discarded(install: Install) -> None:
    """AC-107: lo que dejo a medias no aparece, y al arrancar se vacia."""
    store = install.store()
    pending = store.begin(Backup(BackupOrigin.DAILY, at(1)).id)
    (pending.database).write_bytes(b"a medias")

    store.discard_unfinished()

    assert install.unfinished() == []
    assert store.list() == []


def test_removing_a_backup_is_all_or_nothing(install: Install) -> None:
    store = install.store()
    first = install.take(store).run(BackupOrigin.DAILY, at(1))
    second = install.take(store).run(BackupOrigin.DAILY, at(2))

    store.remove(first.id)
    store.remove(first.id)

    assert store.list() == [second]
    assert install.unfinished() == []
    assert store.remove_unused_files() == 0


def test_contents_still_used_are_kept(install: Install) -> None:
    store = install.store()
    first = install.take(store).run(BackupOrigin.DAILY, at(1))
    install.put("fotos/coche.jpg", b"otra foto")
    install.take(store).run(BackupOrigin.DAILY, at(2))

    store.remove(first.id)

    assert store.remove_unused_files() == 1
    assert sha(FILES["fotos/coche.jpg"]) not in {path.name for path in install.contents()}
    assert sha(FILES["ab/cd/manual.pdf"]) in {path.name for path in install.contents()}


def test_a_damaged_listing_stops_the_cleaning(install: Install) -> None:
    """Si no se sabe que usa una copia, no se borra ningun contenido."""
    store = install.store()
    first = install.take(store).run(BackupOrigin.DAILY, at(1))
    install.put("fotos/coche.jpg", b"otra foto")
    second = install.take(store).run(BackupOrigin.DAILY, at(2))
    store.remove(first.id)
    (install.backups / "copias" / second.id / "lista.json").write_text("no es una lista")
    contents = install.contents()

    with pytest.raises(BackupFailedError) as failure:
        store.remove_unused_files()

    assert failure.value.reason is FailureReason.DAMAGED
    assert install.contents() == contents


def test_nothing_to_clean_in_a_new_install(tmp_path: Path) -> None:
    store = LocalBackupStore(tmp_path / "backups")
    store.discard_unfinished()
    store.remove("20261201T020000Z-diaria")
    assert store.remove_unused_files() == 0
    assert RotateBackups(store, UTC).run(DAY_1) == []
