"""El estado del sistema, y el latido de cada servicio (ADR-0028).

Solo mira: no anota nada en `audit_log`, ni dice nada de ningun taller (SYS-R002).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from app.contexts.ops.domain.system import (
    Disk,
    DiskUsage,
    Place,
    Service,
    ServiceStatus,
    group_by_disk,
)
from app.contexts.ops.ports.system import DatabaseRevision, Disks, Heartbeats
from app.shared.clock import Clock
from app.shared.errors import ServiceUnavailableError
from app.shared.principal import Principal, Role


@dataclass(frozen=True)
class DatabaseStatus:
    revision: str | None
    up_to_date: bool


@dataclass(frozen=True)
class SystemReport:
    version: str
    database: DatabaseStatus
    disks: tuple[Disk, ...]
    services: tuple[ServiceStatus, ...]


class SystemStatus:
    def __init__(
        self,
        heartbeats: Mapping[Service, Heartbeats],
        disks: Disks,
        places: Mapping[Place, Path],
        revision: DatabaseRevision,
        version: str,
        clock: Clock,
    ) -> None:
        self._heartbeats = heartbeats
        self._disks = disks
        self._places = places
        self._revision = revision
        self._version = version
        self._clock = clock

    def check(self, actor: Principal) -> SystemReport:
        """Solo el `admin` (SYS-R001)."""
        actor.require_role(Role.ADMIN)
        revision = self._revision.current()
        return SystemReport(
            version=self._version,
            database=DatabaseStatus(revision, revision == self._revision.latest()),
            disks=group_by_disk([(place, self._usage(place)) for place in Place]),
            services=tuple(self._service(service) for service in Service),
        )

    def _usage(self, place: Place) -> DiskUsage | None:
        try:
            return self._disks.usage(self._places[place])
        except ServiceUnavailableError:
            return None

    def _service(self, service: Service) -> ServiceStatus:
        try:
            last_beat = self._heartbeats[service].last_beat(service)
        except ServiceUnavailableError:
            return ServiceStatus.unknown(service)
        return ServiceStatus.from_beat(service, last_beat, self._clock())


class Beat:
    """Un latido de un servicio. Mientras esta en pausa, no late: el worker, mientras se restaura,
    porque la base se esta cambiando (SYS-R003, OPS-R009)."""

    def __init__(
        self,
        heartbeats: Heartbeats,
        service: Service,
        clock: Clock,
        paused: Callable[[], bool] = lambda: False,
    ) -> None:
        self._heartbeats = heartbeats
        self._service = service
        self._clock = clock
        self._paused = paused

    def __call__(self) -> bool:
        """Si ha latido."""
        if self._paused():
            return False
        self._heartbeats.beat(self._service, self._clock())
        return True
