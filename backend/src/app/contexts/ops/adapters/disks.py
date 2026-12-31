"""Cuanto le queda a cada disco (SYS-R004)."""

from __future__ import annotations

import shutil
from pathlib import Path

from app.contexts.ops.domain.system import DiskUsage
from app.shared.errors import ServiceUnavailableError


class LocalDisks:
    def usage(self, place: Path) -> DiskUsage:
        """Sin crear la carpeta: sin el disco de las copias, se crearia en otro disco, y ese es el
        que se mediria."""
        try:
            device = place.stat().st_dev
            usage = shutil.disk_usage(place)
        except OSError as error:
            raise ServiceUnavailableError("No se encuentra el disco") from error
        # Lo mismo que miran las subidas: lo libre para la aplicacion, no lo reservado.
        return DiskUsage(device, usage.free, usage.total)
