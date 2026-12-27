"""El mantenimiento mientras se restaura una copia (OPS-R009, ops_contracts.md, «Mantenimiento»)."""

from __future__ import annotations

from typing import Protocol


class Maintenance(Protocol):
    """Lo pone y lo quita `copias`. La API y el worker lo miran."""

    def is_on(self) -> bool:
        """Falso si el disco de las copias no esta: sin el no se puede estar restaurando."""

    def turn_on(self) -> None: ...

    def turn_off(self) -> None: ...
