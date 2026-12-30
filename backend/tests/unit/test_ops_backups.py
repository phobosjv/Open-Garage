"""Una copia: su nombre, su plazo, si cabe y cuando toca la diaria (TEST-R003)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.contexts.ops.domain.backup import (
    MIN_FREE_BYTES,
    Backup,
    BackupFailedError,
    BackupOrigin,
    FailureReason,
    NotABackupIdError,
    has_room,
    id_suffix,
)
from app.contexts.ops.domain.schedule import DailySchedule

# Una hora mas que UTC, como Espana en invierno. Fija, para no depender de la imagen.
SERVER_ZONE = timezone(timedelta(hours=1))
AT_3 = datetime(2026, 12, 26, 2, 0, tzinfo=UTC)  # las 3:00 en el servidor


def test_id_is_the_moment_in_utc_and_the_origin() -> None:
    backup = Backup(BackupOrigin.DAILY, AT_3.astimezone(SERVER_ZONE))
    assert backup.id == "20261226T020000Z-diaria"


@pytest.mark.parametrize("origin", list(BackupOrigin))
def test_id_gives_back_the_same_backup(origin: BackupOrigin) -> None:
    backup = Backup(origin, AT_3)
    assert Backup.from_id(backup.id) == backup


def test_same_moment_to_the_second_is_the_same_backup() -> None:
    assert Backup(BackupOrigin.MANUAL, AT_3.replace(microsecond=999)) == Backup(
        BackupOrigin.MANUAL, AT_3
    )


@pytest.mark.parametrize(
    "folder",
    [
        "pre-migracion",
        "20261226T020000Z",
        "20261226T020000Z-otra",
        "2026-12-26-diaria",
        "20261326T020000Z-diaria",
        "2026126T020000Z-diaria",  # strptime lo admite, pero no es su nombre
        "",
    ],
)
def test_other_folders_are_not_backups(folder: str) -> None:
    with pytest.raises(NotABackupIdError):
        Backup.from_id(folder)


def test_moment_without_zone_is_refused() -> None:
    with pytest.raises(ValueError, match="zona horaria"):
        Backup(BackupOrigin.DAILY, datetime(2026, 12, 26, 3, 0))


@pytest.mark.parametrize(
    ("origin", "lifetime"),
    [
        (BackupOrigin.DAILY, None),
        (BackupOrigin.MANUAL, None),
        (BackupOrigin.BEFORE_RESTORE, timedelta(days=14)),
        (BackupOrigin.IMPORTED, timedelta(days=2)),
        (BackupOrigin.FROM_DRIVE, timedelta(days=2)),
    ],
)
def test_only_daily_and_manual_rotate_the_rest_expire(
    origin: BackupOrigin, lifetime: timedelta | None
) -> None:
    backup = Backup(origin, AT_3)
    assert backup.rotates is (lifetime is None)
    assert backup.expires_at == (None if lifetime is None else AT_3 + lifetime)


def test_day_is_the_one_on_the_server() -> None:
    late_at_night = Backup(BackupOrigin.MANUAL, datetime(2026, 12, 25, 23, 30, tzinfo=UTC))
    assert late_at_night.day(SERVER_ZONE).isoformat() == "2026-12-26"


@pytest.mark.parametrize(
    ("free", "to_write", "fits"),
    [
        (MIN_FREE_BYTES + 100, 100, True),
        (MIN_FREE_BYTES + 99, 100, False),
        (MIN_FREE_BYTES, 0, True),
        (MIN_FREE_BYTES - 1, 0, False),
    ],
)
def test_room_leaves_two_gigabytes_free(free: int, to_write: int, fits: bool) -> None:
    assert has_room(free, to_write) is fits


def test_a_failure_carries_only_its_reason() -> None:
    failure = BackupFailedError(FailureReason.STORAGE_FULL)
    assert failure.reason is FailureReason.STORAGE_FULL
    assert str(failure) == "storage_full"


# La copia diaria (OPS-R001)

DAILY = DailySchedule(hour=3, zone=SERVER_ZONE)
YESTERDAY = Backup(BackupOrigin.DAILY, AT_3 - timedelta(days=1))
TODAY = Backup(BackupOrigin.DAILY, AT_3)


@pytest.mark.parametrize(
    ("now", "last", "due"),
    [
        (AT_3 - timedelta(minutes=1), YESTERDAY, False),
        (AT_3, YESTERDAY, True),
        (AT_3, None, True),
        (AT_3 + timedelta(hours=1), TODAY, False),
        # Apagado tres dias: al arrancar despues de la hora, toca; antes, no.
        (AT_3 + timedelta(hours=7), Backup(BackupOrigin.DAILY, AT_3 - timedelta(days=3)), True),
        (AT_3 - timedelta(hours=2), Backup(BackupOrigin.DAILY, AT_3 - timedelta(days=3)), False),
    ],
)
def test_daily_is_due_after_its_hour_once_a_day(
    now: datetime, last: Backup | None, due: bool
) -> None:
    assert DAILY.is_due(now, last) is due


def test_hour_is_on_the_server_not_in_utc() -> None:
    assert DAILY.is_due(AT_3, YESTERDAY) is True
    assert DailySchedule(hour=3, zone=UTC).is_due(AT_3, YESTERDAY) is False


def test_next_daily_is_today_before_its_hour() -> None:
    assert DAILY.next_at(AT_3 - timedelta(hours=1), YESTERDAY) == AT_3


def test_next_daily_is_tomorrow_once_done() -> None:
    assert DAILY.next_at(AT_3 + timedelta(hours=5), TODAY) == AT_3 + timedelta(days=1)


def test_next_daily_is_now_when_due() -> None:
    now = (AT_3 + timedelta(hours=5)).astimezone(SERVER_ZONE)
    next_at = DAILY.next_at(now, YESTERDAY)
    assert next_at == now
    assert next_at.tzinfo is UTC


def test_a_manual_backup_does_not_replace_the_daily() -> None:
    with pytest.raises(ValueError, match="diaria"):
        DAILY.is_due(AT_3, Backup(BackupOrigin.MANUAL, AT_3))


@pytest.mark.parametrize("hour", [-1, 24])
def test_hour_goes_from_0_to_23(hour: int) -> None:
    with pytest.raises(ValueError, match="de 0 a 23"):
        DailySchedule(hour=hour, zone=SERVER_ZONE)


@pytest.mark.parametrize("hour", [0, 23])
def test_first_and_last_hours_are_valid(hour: int) -> None:
    assert DailySchedule(hour=hour, zone=SERVER_ZONE).hour == hour


@pytest.mark.parametrize("origin", list(BackupOrigin))
def test_the_end_of_the_id_says_its_origin(origin: BackupOrigin) -> None:
    """Con el, la subida deja fuera las traidas (OPS-R006)."""
    assert Backup(origin, AT_3).id.endswith(f"-{id_suffix(origin)}")
