"""Cuentas: como nacen, cuando pueden entrar y quien las gestiona (IDN-R001 a IDN-R008).

Cada forma de crear una cuenta tiene su propia funcion. La que usan los responsables no
admite ni otro taller ni el rol `admin`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from app.shared.errors import NotFoundError, PermissionDeniedError, ValidationError
from app.shared.ids import new_id
from app.shared.principal import Principal, Role

TEMPORARY_PASSWORD_LIFETIME = timedelta(days=7)

_USERNAME = re.compile(r"[a-z0-9._-]{3,32}")


class AccountNotFoundError(NotFoundError):
    """El mismo aviso si no existe que si es de otro taller (WKS-R004)."""

    def __init__(self) -> None:
        super().__init__("No se encontró la cuenta")


def normalize_username(text: str) -> str:
    """El teclado del movil pone una mayuscula al empezar y un espacio al terminar."""
    return text.strip().lower()


def _valid_username(text: str) -> str:
    username = normalize_username(text)
    if not _USERNAME.fullmatch(username):
        raise ValidationError(
            "El nombre de usuario debe tener de 3 a 32 caracteres: letras sin tilde ni ñ, "
            "números, punto, guion o guion bajo",
            {"fields": ["username"]},
        )
    return username


@dataclass(frozen=True, kw_only=True)
class Account:
    id: str
    workshop_id: str
    username: str
    role: Role
    created_at: datetime
    password_hash: str = field(repr=False)
    temporary_password_expires_at: datetime | None = None
    is_active: bool = True

    @classmethod
    def created_by(
        cls, actor: Principal, username: str, role: Role, password_hash: str, now: datetime
    ) -> Account:
        """Alta en el taller de quien la pide. No se puede indicar otro (WKS-R002)."""
        actor.require_role(Role.OWNER, Role.ADMIN)
        if role is Role.ADMIN:
            raise ValidationError("Ese rol no se puede asignar", {"fields": ["role"]})
        return cls._new(actor.workshop_id, username, role, password_hash, now)

    @classmethod
    def first_owner(
        cls, workshop_id: str, username: str, password_hash: str, now: datetime
    ) -> Account:
        """Solo al crear el taller: despues, los responsables los crea el taller (IDN-R003)."""
        return cls._new(workshop_id, username, Role.OWNER, password_hash, now)

    @classmethod
    def server_admin(
        cls, workshop_id: str, username: str, password_hash: str, now: datetime
    ) -> Account:
        """Solo para el comando del servidor, que pide la contrasena definitiva (IDN-R004)."""
        account = cls._new(workshop_id, username, Role.ADMIN, password_hash, now)
        return account.with_own_password(password_hash)

    @classmethod
    def _new(
        cls, workshop_id: str, username: str, role: Role, password_hash: str, now: datetime
    ) -> Account:
        return cls(
            id=new_id(),
            workshop_id=workshop_id,
            username=_valid_username(username),
            role=role,
            created_at=now,
            password_hash=password_hash,
            temporary_password_expires_at=now + TEMPORARY_PASSWORD_LIFETIME,
        )

    @property
    def must_change_password(self) -> bool:
        return self.temporary_password_expires_at is not None

    def can_log_in(self, now: datetime) -> bool:
        expires_at = self.temporary_password_expires_at
        return self.is_active and (expires_at is None or now < expires_at)

    def with_own_password(self, password_hash: str) -> Account:
        """La ha elegido su titular, asi que deja de ser temporal."""
        return replace(self, password_hash=password_hash, temporary_password_expires_at=None)

    def made_admin(self) -> Account:
        """Solo desde el servidor (IDN-R004). Sigue en su taller (IDN-R001) y con su contrasena."""
        if self.role is Role.ADMIN:
            raise ValidationError("Esa cuenta ya es de administrador")
        if self.role is not Role.OWNER:
            # A un `user` le daria el mando de su taller sin que su responsable lo decidiera.
            raise ValidationError("Solo se puede hacer administrador a un responsable")
        if not self.is_active:
            raise ValidationError("Esa cuenta está desactivada")
        return replace(self, role=Role.ADMIN)

    def password_reset_by(self, actor: Principal, password_hash: str, now: datetime) -> Account:
        """Unica operacion con la que el administrador llega a otro taller (ADR-0016)."""
        if not (actor.role is Role.ADMIN and self.role is Role.OWNER):
            self._ensure_managed_by(actor)
        return replace(
            self,
            password_hash=password_hash,
            temporary_password_expires_at=now + TEMPORARY_PASSWORD_LIFETIME,
        )

    def deactivated_by(self, actor: Principal) -> Account:
        self._ensure_managed_by(actor)
        return replace(self, is_active=False)

    def reactivated_by(self, actor: Principal) -> Account:
        self._ensure_managed_by(actor)
        return replace(self, is_active=True)

    def _ensure_managed_by(self, actor: Principal) -> None:
        actor.require_role(Role.OWNER, Role.ADMIN)
        if self.workshop_id != actor.workshop_id:
            # Antes que cualquier otro motivo: que exista no se revela.
            raise AccountNotFoundError
        if self.role is Role.ADMIN:
            raise PermissionDeniedError(
                "Las cuentas de administrador solo se gestionan desde el servidor"
            )
        if self.id == actor.account_id:
            raise PermissionDeniedError("Esto no se puede hacer con tu propia cuenta")
