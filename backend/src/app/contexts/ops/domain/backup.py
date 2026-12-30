"""Una copia de seguridad: de donde viene, como se llama y cuanto dura (ops_spec.md)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, tzinfo
from enum import StrEnum

# El mismo margen que deja la subida de documentos: una copia no puede dejar sin sitio a la
# aplicacion (OPS-R004).
MIN_FREE_BYTES = 2 * 1024**3

_ID_TIME_FORMAT = "%Y%m%dT%H%M%SZ"


class BackupOrigin(StrEnum):
    DAILY = "daily"
    MANUAL = "manual"
    BEFORE_RESTORE = "before_restore"
    IMPORTED = "imported"
    FROM_DRIVE = "from_drive"


# El final del identificador. Es el nombre de una carpeta, y quien administra la ve.
_ID_SUFFIXES = {
    BackupOrigin.DAILY: "diaria",
    BackupOrigin.MANUAL: "manual",
    BackupOrigin.BEFORE_RESTORE: "previa",
    BackupOrigin.IMPORTED: "importada",
    BackupOrigin.FROM_DRIVE: "drive",
}
_ORIGINS_BY_SUFFIX = {suffix: origin for origin, suffix in _ID_SUFFIXES.items()}


def id_suffix(origin: BackupOrigin) -> str:
    """Como termina el nombre de sus copias, tras el guion."""
    return _ID_SUFFIXES[origin]


# Las que no rotan: estan para deshacer una restauracion o para restaurarlas.
_LIFETIMES = {
    BackupOrigin.BEFORE_RESTORE: timedelta(days=14),
    BackupOrigin.IMPORTED: timedelta(days=2),
    BackupOrigin.FROM_DRIVE: timedelta(days=2),
}


class NotABackupIdError(ValueError):
    """Un nombre de carpeta que no es el de una copia: no se toca."""


@dataclass(frozen=True)
class Backup:
    origin: BackupOrigin
    created_at: datetime

    def __post_init__(self) -> None:
        if self.created_at.tzinfo is None:
            raise ValueError("La fecha de una copia lleva su zona horaria")
        # Como en su nombre: asi es igual a la que se lee de su carpeta.
        exact = self.created_at.astimezone(UTC).replace(microsecond=0)
        object.__setattr__(self, "created_at", exact)

    @property
    def id(self) -> str:
        moment = self.created_at.astimezone(UTC).strftime(_ID_TIME_FORMAT)
        return f"{moment}-{_ID_SUFFIXES[self.origin]}"

    @classmethod
    def from_id(cls, backup_id: str) -> Backup:
        moment, _, suffix = backup_id.partition("-")
        origin = _ORIGINS_BY_SUFFIX.get(suffix)
        if origin is None:
            raise NotABackupIdError(backup_id)
        try:
            created_at = datetime.strptime(moment, _ID_TIME_FORMAT).replace(tzinfo=UTC)
        except ValueError as error:
            raise NotABackupIdError(backup_id) from error
        backup = cls(origin, created_at)
        # Lo que strptime admite de mas, como un mes de una cifra, daria otro nombre.
        if backup.id != backup_id:
            raise NotABackupIdError(backup_id)
        return backup

    @property
    def rotates(self) -> bool:
        """Las diarias y las hechas a mano siguen OPS-R002. Las demas, su plazo."""
        return self.origin not in _LIFETIMES

    @property
    def expires_at(self) -> datetime | None:
        lifetime = _LIFETIMES.get(self.origin)
        return None if lifetime is None else self.created_at + lifetime

    def day(self, zone: tzinfo) -> date:
        """El dia en la hora del servidor: es el que se ve en la lista."""
        return self.created_at.astimezone(zone).date()


MANIFEST_FORMAT = 1


@dataclass(frozen=True, kw_only=True)
class Manifest:
    """Lo que dice `lista.json`: que es la copia y que ficheros usaba."""

    backup: Backup
    app_version: str
    schema_revision: str
    files: Mapping[str, str]  # ruta en STORAGE_ROOT -> sha256 de su contenido
    bytes: int


class FailureReason(StrEnum):
    """Lista cerrada: el texto de un error puede llevar parte de los datos de acceso (OPS-R012)."""

    UNEXPECTED_ERROR = "unexpected_error"
    INTERRUPTED = "interrupted"
    STORAGE_FULL = "storage_full"
    TARGET_UNAVAILABLE = "target_unavailable"
    NO_KEY = "no_key"
    NOT_CONNECTED = "not_connected"
    REMOTE_UNAUTHORIZED = "remote_unauthorized"
    REMOTE_NOT_FOUND = "remote_not_found"
    REMOTE_HOST_CHANGED = "remote_host_changed"
    REMOTE_FULL = "remote_full"
    REMOTE_UNREACHABLE = "remote_unreachable"
    WRONG_KEY = "wrong_key"
    NOT_AN_EXPORT = "not_an_export"
    DAMAGED = "damaged"
    NEWER_VERSION = "newer_version"
    MIGRATION_FAILED = "migration_failed"


class BackupFailedError(Exception):
    """Un encargo que no ha salido. Solo lleva el motivo."""

    def __init__(self, reason: FailureReason) -> None:
        super().__init__(reason.value)
        self.reason = reason


def has_room(free_bytes: int, bytes_to_write: int) -> bool:
    """Cabe lo que falta por escribir y queda el margen (OPS-R004)."""
    return free_bytes - bytes_to_write >= MIN_FREE_BYTES
