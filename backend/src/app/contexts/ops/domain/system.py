"""El estado del sistema: si los servicios laten y cuanto le queda a cada disco (ADR-0028).

Solo las reglas (SYS-R003, SYS-R004). Lo que se mide llega por los puertos.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from app.contexts.ops.domain.backup import MIN_FREE_BYTES

# Deja pasar dos latidos perdidos por una base ocupada (SYS-R003).
STOPPED_AFTER = timedelta(minutes=3)
# Avisar solo cuando ya no se puede subir nada seria avisar tarde (SYS-R004).
LOW_FREE_BYTES = 5 * 1024**3
FULL_FREE_BYTES = MIN_FREE_BYTES


class Service(StrEnum):
    WORKER = "worker"
    COPIAS = "copias"


class ServiceState(StrEnum):
    RUNNING = "running"
    STOPPED = "stopped"
    NEVER_SEEN = "never_seen"
    # No se puede leer donde late: a `copias`, cuando falta el disco de las copias.
    UNKNOWN = "unknown"


class Place(StrEnum):
    """Los sitios que se miden, en el orden en que salen."""

    DATABASE = "database"
    DOCUMENTS = "documents"
    BACKUPS = "backups"


class DiskState(StrEnum):
    OK = "ok"
    LOW = "low"
    FULL = "full"
    MISSING = "missing"


@dataclass(frozen=True)
class ServiceStatus:
    service: Service
    state: ServiceState
    last_seen_at: datetime | None

    @classmethod
    def from_beat(
        cls, service: Service, last_beat: datetime | None, now: datetime
    ) -> ServiceStatus:
        if last_beat is None:
            return cls(service, ServiceState.NEVER_SEEN, None)
        running = now - last_beat <= STOPPED_AFTER
        return cls(service, ServiceState.RUNNING if running else ServiceState.STOPPED, last_beat)

    @classmethod
    def unknown(cls, service: Service) -> ServiceStatus:
        return cls(service, ServiceState.UNKNOWN, None)


@dataclass(frozen=True)
class DiskUsage:
    device: int  # para juntar los sitios que comparten disco
    free_bytes: int
    total_bytes: int


@dataclass(frozen=True)
class Disk:
    """Uno distinto, con los sitios que guarda. Sin `usage`, no se encuentra."""

    holds: tuple[Place, ...]
    usage: DiskUsage | None

    @property
    def state(self) -> DiskState:
        if self.usage is None:
            return DiskState.MISSING
        if self.usage.free_bytes < FULL_FREE_BYTES:
            return DiskState.FULL
        if self.usage.free_bytes < LOW_FREE_BYTES:
            return DiskState.LOW
        return DiskState.OK


def group_by_disk(measured: Sequence[tuple[Place, DiskUsage | None]]) -> tuple[Disk, ...]:
    """Uno por disco, en el orden de su primer sitio. Los que no se encuentran, cada uno aparte:
    no se sabe en que disco estan."""
    holds: dict[int, list[Place]] = {}
    usages: dict[int, DiskUsage] = {}
    order: list[int | Place] = []
    for place, usage in measured:
        if usage is None:
            order.append(place)
        elif usage.device in holds:
            holds[usage.device].append(place)
        else:
            holds[usage.device] = [place]
            usages[usage.device] = usage
            order.append(usage.device)
    return tuple(
        Disk((key,), None) if isinstance(key, Place) else Disk(tuple(holds[key]), usages[key])
        for key in order
    )
