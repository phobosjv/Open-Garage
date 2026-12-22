"""Talleres. Solo los administra el `admin`, y se desactivan en vez de borrarse (IDN-R008)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime

from app.shared.errors import ConflictError, ValidationError
from app.shared.ids import new_id
from app.shared.principal import Principal, Role

MAX_NAME_LENGTH = 80


def _valid_name(text: str) -> str:
    name = text.strip()
    if not 1 <= len(name) <= MAX_NAME_LENGTH:
        raise ValidationError(
            f"El nombre del taller debe tener entre 1 y {MAX_NAME_LENGTH} caracteres",
            {"fields": ["name"]},
        )
    return name


@dataclass(frozen=True, kw_only=True)
class Workshop:
    id: str
    name: str
    created_at: datetime
    is_active: bool = True

    @classmethod
    def create(cls, name: str, now: datetime) -> Workshop:
        """No pide quien lo crea: el primero lo crea el comando del servidor, sin cuentas aun."""
        return cls(id=new_id(), name=_valid_name(name), created_at=now)

    def renamed_by(self, actor: Principal, name: str) -> Workshop:
        actor.require_role(Role.ADMIN)
        return replace(self, name=_valid_name(name))

    def deactivated_by(self, actor: Principal) -> Workshop:
        actor.require_role(Role.ADMIN)
        if self.id == actor.workshop_id:
            raise ConflictError("No puedes desactivar tu propio taller")
        return replace(self, is_active=False)

    def reactivated_by(self, actor: Principal) -> Workshop:
        actor.require_role(Role.ADMIN)
        return replace(self, is_active=True)
