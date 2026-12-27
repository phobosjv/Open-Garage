"""El mantenimiento es un fichero junto a las copias: lo ven la API, el worker y `copias`."""

from __future__ import annotations

from pathlib import Path

from app.config import MAINTENANCE_FLAG_NAME


class MaintenanceFlag:
    def __init__(self, target: Path) -> None:
        self._flag = target / MAINTENANCE_FLAG_NAME

    def is_on(self) -> bool:
        """La API lo mira en cada peticion: un disco que falla no debe pararla entera."""
        try:
            return self._flag.is_file()
        except OSError:
            return False

    def turn_on(self) -> None:
        self._flag.parent.mkdir(parents=True, exist_ok=True)
        self._flag.touch()

    def turn_off(self) -> None:
        self._flag.unlink(missing_ok=True)
