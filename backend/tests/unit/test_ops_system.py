"""El estado del sistema y el latido, sin disco ni base de datos (TEST-R003, system_spec.md)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.contexts.ops.application.system import Beat, DatabaseStatus, SystemStatus
from app.contexts.ops.domain.system import (
    Disk,
    DiskState,
    DiskUsage,
    Place,
    Service,
    ServiceState,
    ServiceStatus,
    group_by_disk,
)
from app.shared.errors import PermissionDeniedError, ServiceUnavailableError
from app.shared.principal import Principal, Role

NOW = datetime(2026, 12, 31, 15, 0, tzinfo=UTC)
GB = 1024**3
ADMIN = Principal("cuenta-admin", "taller-admin", Role.ADMIN)
PLACES = {
    Place.DATABASE: Path("datos"),
    Place.DOCUMENTS: Path("datos/ficheros"),
    Place.BACKUPS: Path("copias"),
}


def usage(device: int = 1, free: int = 40 * GB) -> DiskUsage:
    return DiskUsage(device, free, 80 * GB)


class FakeHeartbeats:
    def __init__(self, last: datetime | None = None, *, unavailable: bool = False) -> None:
        self.last = last
        self.unavailable = unavailable
        self.beats: list[tuple[Service, datetime]] = []

    def beat(self, service: Service, at: datetime) -> None:
        self.beats.append((service, at))
        self.last = at

    def last_beat(self, service: Service) -> datetime | None:
        if self.unavailable:
            raise ServiceUnavailableError("sin estado.db")
        return self.last


class FakeDisks:
    def __init__(self, usages: dict[Path, DiskUsage]) -> None:
        self.usages = usages

    def usage(self, place: Path) -> DiskUsage:
        if place not in self.usages:
            raise ServiceUnavailableError("no se encuentra")
        return self.usages[place]


class FakeRevision:
    def __init__(self, current: str | None = "0015", latest: str | None = "0015") -> None:
        self._current = current
        self._latest = latest

    def current(self) -> str | None:
        return self._current

    def latest(self) -> str | None:
        return self._latest


def status(
    heartbeats: dict[Service, FakeHeartbeats] | None = None,
    disks: FakeDisks | None = None,
    revision: FakeRevision | None = None,
) -> SystemStatus:
    beats = heartbeats or {service: FakeHeartbeats(NOW) for service in Service}
    measured = disks or FakeDisks({place: usage() for place in PLACES.values()})
    return SystemStatus(
        beats, measured, PLACES, revision or FakeRevision(), "2026.12.31", lambda: NOW
    )


# --- Los servicios


@pytest.mark.parametrize(
    ("ago", "state"),
    [
        (timedelta(0), ServiceState.RUNNING),
        (timedelta(minutes=3), ServiceState.RUNNING),
        (timedelta(minutes=3, microseconds=1), ServiceState.STOPPED),
        (timedelta(minutes=4), ServiceState.STOPPED),
        # Otro reloj un poco adelantado no lo da por parado.
        (-timedelta(seconds=5), ServiceState.RUNNING),
    ],
    ids=["now", "3_min", "just_over_3_min", "4_min", "ahead"],
)
def test_a_service_runs_while_it_has_beaten_in_3_minutes(
    ago: timedelta, state: ServiceState
) -> None:
    """SYS-R003, AC-101."""
    found = ServiceStatus.from_beat(Service.WORKER, NOW - ago, NOW)

    assert found == ServiceStatus(Service.WORKER, state, NOW - ago)


def test_a_service_that_never_beat_never_started() -> None:
    """AC-102."""
    found = ServiceStatus.from_beat(Service.COPIAS, None, NOW)

    assert found == ServiceStatus(Service.COPIAS, ServiceState.NEVER_SEEN, None)


def test_where_it_beats_cannot_be_read() -> None:
    assert ServiceStatus.unknown(Service.COPIAS) == ServiceStatus(
        Service.COPIAS, ServiceState.UNKNOWN, None
    )


# --- Los discos


@pytest.mark.parametrize(
    ("free", "state"),
    [
        (5 * GB, DiskState.OK),
        (5 * GB - 1, DiskState.LOW),
        (4 * GB, DiskState.LOW),
        (2 * GB, DiskState.LOW),
        (2 * GB - 1, DiskState.FULL),
        (0, DiskState.FULL),
    ],
    ids=["5_gb", "just_under_5_gb", "4_gb", "2_gb", "just_under_2_gb", "nothing"],
)
def test_a_disk_is_low_under_5_gb_and_full_under_2_gb(free: int, state: DiskState) -> None:
    """SYS-R004, AC-104."""
    assert Disk((Place.DOCUMENTS,), usage(free=free)).state is state


def test_a_disk_that_is_not_found_is_missing() -> None:
    """AC-201."""
    assert Disk((Place.BACKUPS,), None).state is DiskState.MISSING


def test_places_on_one_disk_come_out_once() -> None:
    """AC-103: con la instalacion de siempre, los tres en el mismo."""
    one = usage()

    disks = group_by_disk([(place, one) for place in Place])

    assert disks == (Disk((Place.DATABASE, Place.DOCUMENTS, Place.BACKUPS), one),)


def test_each_disk_comes_out_with_what_it_holds_in_order_of_its_first_place() -> None:
    """AC-103."""
    main, external = usage(device=1), usage(device=2, free=900 * GB)

    disks = group_by_disk(
        [(Place.DATABASE, main), (Place.DOCUMENTS, external), (Place.BACKUPS, main)]
    )

    assert disks == (
        Disk((Place.DATABASE, Place.BACKUPS), main),
        Disk((Place.DOCUMENTS,), external),
    )


def test_places_not_found_come_out_each_apart() -> None:
    """No se sabe en que disco estan: no se juntan con nada."""
    main = usage()

    disks = group_by_disk([(Place.DATABASE, main), (Place.DOCUMENTS, None), (Place.BACKUPS, None)])

    assert disks == (
        Disk((Place.DATABASE,), main),
        Disk((Place.DOCUMENTS,), None),
        Disk((Place.BACKUPS,), None),
    )


# --- El estado entero


def test_all_well() -> None:
    """AC-001."""
    report = status().check(ADMIN)

    assert report.version == "2026.12.31"
    assert report.database == DatabaseStatus("0015", up_to_date=True)
    assert [disk.state for disk in report.disks] == [DiskState.OK]
    assert report.services == (
        ServiceStatus(Service.WORKER, ServiceState.RUNNING, NOW),
        ServiceStatus(Service.COPIAS, ServiceState.RUNNING, NOW),
    )


def test_a_database_behind_the_server_is_not_up_to_date() -> None:
    report = status(revision=FakeRevision(current="0014", latest="0015")).check(ADMIN)

    assert report.database == DatabaseStatus("0014", up_to_date=False)


def test_each_place_is_measured_where_it_is() -> None:
    database, documents = usage(device=1), usage(device=2, free=GB)
    disks = FakeDisks({PLACES[Place.DATABASE]: database, PLACES[Place.DOCUMENTS]: documents})

    report = status(disks=disks).check(ADMIN)

    assert report.disks == (
        Disk((Place.DATABASE,), database),
        Disk((Place.DOCUMENTS,), documents),
        Disk((Place.BACKUPS,), None),
    )


def test_without_the_backups_disk_copias_is_unknown() -> None:
    """AC-201: su `estado.db` esta en ese disco."""
    heartbeats = {
        Service.WORKER: FakeHeartbeats(NOW - timedelta(minutes=1)),
        Service.COPIAS: FakeHeartbeats(unavailable=True),
    }

    report = status(heartbeats=heartbeats).check(ADMIN)

    assert report.services == (
        ServiceStatus(Service.WORKER, ServiceState.RUNNING, NOW - timedelta(minutes=1)),
        ServiceStatus(Service.COPIAS, ServiceState.UNKNOWN, None),
    )


@pytest.mark.parametrize("role", [Role.OWNER, Role.USER])
def test_only_the_admin_looks(role: Role) -> None:
    """SYS-R001, AC-301."""
    with pytest.raises(PermissionDeniedError):
        status().check(Principal("cuenta", "taller", role))


# --- El latido


def test_a_beat_is_now() -> None:
    heartbeats = FakeHeartbeats()

    assert Beat(heartbeats, Service.WORKER, lambda: NOW)() is True

    assert heartbeats.beats == [(Service.WORKER, NOW)]


def test_no_beat_while_paused() -> None:
    """AC-112: el worker, mientras se restaura."""
    heartbeats = FakeHeartbeats()
    restoring = [True]
    beat = Beat(heartbeats, Service.WORKER, lambda: NOW, paused=lambda: restoring[0])

    assert beat() is False
    assert heartbeats.beats == []

    restoring[0] = False
    assert beat() is True
    assert heartbeats.beats == [(Service.WORKER, NOW)]
