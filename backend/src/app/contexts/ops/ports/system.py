"""Lo que mira el estado del sistema: los latidos, los discos y la migracion (ARCH-R003)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Protocol

from app.contexts.ops.domain.system import DiskUsage, Service


class Heartbeats(Protocol):
    """Donde late un servicio: la base principal o `estado.db`.

    Si no se puede escribir o leer, lanza ServiceUnavailableError.
    """

    def beat(self, service: Service, at: datetime) -> None:
        """El ultimo latido pasa a ser este."""

    def last_beat(self, service: Service) -> datetime | None:
        """El ultimo, o nada si nunca latio."""


class Disks(Protocol):
    def usage(self, place: Path) -> DiskUsage:
        """Lo del disco donde esta ese sitio. No crea nada.

        Si no se encuentra, lanza ServiceUnavailableError.
        """


class DatabaseRevision(Protocol):
    """En que migracion esta la base principal, y cual es la ultima que conoce este servidor."""

    def current(self) -> str | None: ...

    def latest(self) -> str | None: ...
