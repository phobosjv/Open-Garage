"""Registro de las acciones de administracion, comun a todos los contextos (DATA-R009).

Solo identificadores: nunca nombres ni valores anteriores. No hay forma de modificar ni de
borrar una anotacion.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class AuditEntry:
    action: str
    target_id: str
    actor_account_id: str | None  # None: comando del servidor
    workshop_id: str | None  # None: accion comun a toda la instalacion
    occurred_at: datetime


class AuditLog(Protocol):
    def record(self, entry: AuditEntry) -> None: ...
