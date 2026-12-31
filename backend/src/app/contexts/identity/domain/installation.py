"""El nombre de la aplicacion y su logo. Son de toda la instalacion (IDN-R017, IDN-R019)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime

from app.shared.errors import DomainError, FileTooLargeError, NotFoundError, ValidationError
from app.shared.principal import Principal, Role

DEFAULT_NAME = "Open Garage"
MAX_NAME_LENGTH = 40
MAX_LOGO_SIDE = 512
_MAX_LOGO_MB = 1
MAX_LOGO_BYTES = _MAX_LOGO_MB * 1024**2
# El disco se comparte con otros programas del servidor. Es el mismo margen de los documentos.
MIN_FREE_BYTES = 2 * 1024**3


class InvalidLogoError(ValidationError):
    def __init__(self) -> None:
        super().__init__(f"El logo tiene que ser un PNG de como mucho {MAX_LOGO_SIDE} px de lado")


class LogoTooHeavyError(FileTooLargeError):
    def __init__(self) -> None:
        # Otro mensaje que el de los documentos: quien lo ve no sabe cuanto pesa su logo.
        DomainError.__init__(
            self,
            "El logo ocupa demasiado. Prueba con una imagen más sencilla",
            {"max_upload_mb": _MAX_LOGO_MB},
        )


class LogoNotFoundError(NotFoundError):
    def __init__(self) -> None:
        super().__init__("No hay logo")


def check_logo_size(width: int, height: int) -> None:
    """Se mira antes de abrir la imagen: una enorme ocuparia toda la memoria del servidor."""
    if max(width, height) > MAX_LOGO_SIDE:
        raise InvalidLogoError


def _valid_name(text: str) -> str:
    name = text.strip()
    if not 1 <= len(name) <= MAX_NAME_LENGTH or name.splitlines() != [name]:
        raise ValidationError(
            f"Escribe un nombre de 1 a {MAX_NAME_LENGTH} caracteres, en una sola línea",
            {"fields": ["name"]},
        )
    return name


@dataclass(frozen=True, kw_only=True)
class Installation:
    """Hay una sola. Con logo, tiene tambien su icono: las dos rutas van siempre juntas."""

    name: str
    updated_at: datetime
    logo_path: str | None = None
    icon_path: str | None = None

    def renamed_by(self, actor: Principal, name: str, now: datetime) -> Installation:
        """Con el mismo nombre, queda igual."""
        actor.require_role(Role.ADMIN)
        valid = _valid_name(name)
        return self if valid == self.name else replace(self, name=valid, updated_at=now)

    def with_logo_by(
        self, actor: Principal, logo_path: str, icon_path: str, now: datetime
    ) -> Installation:
        actor.require_role(Role.ADMIN)
        return replace(self, logo_path=logo_path, icon_path=icon_path, updated_at=now)

    def without_logo_by(self, actor: Principal, now: datetime) -> Installation:
        actor.require_role(Role.ADMIN)
        return replace(self, logo_path=None, icon_path=None, updated_at=now)
