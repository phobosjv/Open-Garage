"""Lo que comparten las pruebas del estado del sistema (system_spec.md)."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.contexts.ops.domain.system import DiskUsage
from app.shared.errors import ServiceUnavailableError

GB = 1024**3


class FakeDisks:
    """Cada sitio, en el disco que se le diga. Uno que no se dice no se encuentra.

    Pasa la misma suite de contrato que el de verdad (TEST-R005): ninguna prueba llena un disco.
    """

    def __init__(self) -> None:
        self.usages: dict[Path, DiskUsage] = {}

    def put(self, place: Path, device: int = 1, free: int = 40 * GB, total: int = 80 * GB) -> None:
        self.usages[place] = DiskUsage(device, free, total)

    def usage(self, place: Path) -> DiskUsage:
        if place not in self.usages:
            raise ServiceUnavailableError("No se encuentra el disco")
        return self.usages[place]


class FakeLog:
    def __init__(self) -> None:
        self.events: list[tuple[str, str]] = []

    def warning(self, event: str, **_values: Any) -> None:
        self.events.append(("warning", event))

    def exception(self, event: str, **_values: Any) -> None:
        self.events.append(("exception", event))


def wait_until(condition: Callable[[], bool], seconds: float = 10) -> None:
    """Para lo que hace otro hilo: mira cada poco, y falla si no llega a tiempo."""
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError("No ha pasado a tiempo")
        time.sleep(0.005)
