"""Quien hace la peticion. Lo obtiene `identity` y lo usan todos los contextos."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from app.shared.errors import PermissionDeniedError


class Role(StrEnum):
    ADMIN = "admin"
    OWNER = "owner"
    USER = "user"


@dataclass(frozen=True)
class Principal:
    """Sale siempre de la sesion, nunca de un parametro de la peticion (WKS-R002)."""

    account_id: str
    workshop_id: str
    role: Role

    def require_role(self, *roles: Role) -> None:
        if self.role not in roles:
            raise PermissionDeniedError("No tienes permiso para esta operación")
