"""Que copias se borran al rotar (OPS-R002, ops_acceptance_tests.md AC-101 a AC-113)."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime, timedelta, timezone

from app.contexts.ops.domain.backup import Backup, BackupOrigin
from app.contexts.ops.domain.retention import backups_to_remove

SERVER_ZONE = timezone(timedelta(hours=1))
# El dia 1 a las 3:00 en el servidor.
DAY_1 = datetime(2026, 12, 1, 2, 0, tzinfo=UTC)


def at(day: int, hours: float = 0) -> datetime:
    return DAY_1 + timedelta(days=day - 1, hours=hours)


def daily(day: int) -> Backup:
    return Backup(BackupOrigin.DAILY, at(day))


def rotate(backups: Iterable[Backup], now: datetime) -> list[Backup]:
    """Lo que queda, como en el servidor: tras cada copia se rota."""
    current = list(backups)
    removed = backups_to_remove(current, now, SERVER_ZONE)
    return [backup for backup in current if backup not in removed]


def days_of(backups: Iterable[Backup]) -> list[int]:
    return sorted((backup.created_at - DAY_1).days + 1 for backup in backups)


def every_day_until(last_day: int) -> list[Backup]:
    kept: list[Backup] = []
    for day in range(1, last_day + 1):
        kept = rotate([*kept, daily(day)], at(day, hours=0.5))
    return kept


def test_nothing_to_rotate() -> None:
    assert backups_to_remove([], at(1), SERVER_ZONE) == []


def test_first_week_keeps_everything() -> None:
    assert days_of(every_day_until(7)) == [1, 2, 3, 4, 5, 6, 7]


def test_two_weeks_of_backups() -> None:
    """AC-101: siete dias, y una de hace entre 8 y 14 dias contando hoy."""
    assert days_of(every_day_until(14)) == [1, 8, 9, 10, 11, 12, 13, 14]
    assert days_of(every_day_until(15)) == [8, 9, 10, 11, 12, 13, 14, 15]
    assert days_of(every_day_until(22)) == [15, 16, 17, 18, 19, 20, 21, 22]


def test_never_more_than_eight_with_a_backup_every_day() -> None:
    kept: list[Backup] = []
    for day in range(1, 60):
        kept = rotate([*kept, daily(day)], at(day, hours=0.5))
        assert len(kept) <= 8
        assert min(days_of(kept)) >= day - 13


def test_several_backups_the_same_day() -> None:
    """AC-102: mientras es de los 7 mas recientes se guardan todas; luego, la ultima."""
    morning = Backup(BackupOrigin.MANUAL, at(1, hours=7))
    evening = Backup(BackupOrigin.MANUAL, at(1, hours=17))
    kept = [daily(1), morning, evening]
    for day in range(2, 8):
        kept = rotate([*kept, daily(day)], at(day, hours=0.5))
    assert {daily(1), morning, evening} <= set(kept)

    kept = rotate([*kept, daily(8)], at(8, hours=0.5))
    assert evening in kept
    assert daily(1) not in kept
    assert morning not in kept


def test_server_off_for_three_weeks() -> None:
    """AC-103: cuentan los dias que tienen copia, no los del calendario."""
    before = every_day_until(10)
    kept = rotate([*before, daily(31)], at(31, hours=0.5))
    assert days_of(kept) == [5, 6, 7, 8, 9, 10, 31]


def test_what_does_not_rotate_waits_for_its_term() -> None:
    """AC-105: ni rota ni cuenta como un dia con copia."""
    before_restore = Backup(BackupOrigin.BEFORE_RESTORE, at(8, hours=10))
    imported = Backup(BackupOrigin.IMPORTED, at(8, hours=11))
    from_drive = Backup(BackupOrigin.FROM_DRIVE, at(8, hours=12))
    others = [before_restore, imported, from_drive]
    dailies = [daily(day) for day in range(2, 9)]

    assert backups_to_remove([*dailies, *others], at(8, hours=13), SERVER_ZONE) == []
    two_days = at(10, hours=11)
    assert backups_to_remove(others, two_days - timedelta(seconds=1), SERVER_ZONE) == []
    assert backups_to_remove(others, two_days, SERVER_ZONE) == [imported]
    assert backups_to_remove(others, at(22, hours=12), SERVER_ZONE) == [
        before_restore,
        imported,
        from_drive,
    ]


def test_oldest_first() -> None:
    kept = every_day_until(8)
    removed = backups_to_remove([*kept, daily(9), daily(10)], at(30), SERVER_ZONE)
    assert removed == sorted(removed, key=lambda backup: backup.created_at)
    assert days_of(removed) == [1, 2, 3]


def test_a_deleted_customer_leaves_every_backup_within_14_days() -> None:
    """AC-113: borrado el dia 1 despues de su copia, solo esta la de ese dia."""
    assert 1 in days_of(every_day_until(14))
    assert 1 not in days_of(every_day_until(15))


def test_days_are_the_server_ones() -> None:
    """Una copia de las 23:30 en UTC es del dia siguiente en el servidor."""
    early = Backup(BackupOrigin.MANUAL, datetime(2026, 12, 1, 1, 0, tzinfo=UTC))
    late = Backup(BackupOrigin.MANUAL, datetime(2026, 12, 1, 23, 30, tzinfo=UTC))
    later_days = [Backup(BackupOrigin.DAILY, at(day)) for day in range(2, 9)]
    backups = [early, late, *later_days]
    now = at(8, hours=1)

    assert backups_to_remove(backups, now, UTC) == [early]
    assert backups_to_remove(backups, now, SERVER_ZONE) == []
