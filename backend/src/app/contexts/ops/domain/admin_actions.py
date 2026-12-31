"""El registro de administracion: que acciones salen y sobre que es cada una (SYS-R008).

`audit_log` anota tambien lo de dentro de los talleres. Aqui solo sale esta lista cerrada: una
accion nueva no aparece en la web sin decidirlo.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class Subject(StrEnum):
    """Sobre que es una accion, para saber como se nombra."""

    WORKSHOP = "workshop"
    ACCOUNT = "account"
    CATEGORY = "category"
    MODEL = "model"
    BACKUP = "backup"
    DESTINATION = "destination"
    NOTHING = "nothing"


ACCOUNT_RESET = "account.password_reset"

SHOWN: Mapping[str, Subject] = {
    "workshop.created": Subject.WORKSHOP,
    "workshop.renamed": Subject.WORKSHOP,
    "workshop.deactivated": Subject.WORKSHOP,
    "workshop.reactivated": Subject.WORKSHOP,
    # Solo si no es de un responsable en su taller: ver AdminActions.
    ACCOUNT_RESET: Subject.ACCOUNT,
    "account.made_admin": Subject.ACCOUNT,
    "category.created": Subject.CATEGORY,
    "category.renamed": Subject.CATEGORY,
    "category.moved": Subject.CATEGORY,
    "category.deleted": Subject.CATEGORY,
    "vehicle_model.updated": Subject.MODEL,
    "vehicle_model.deleted": Subject.MODEL,
    "document_settings.changed": Subject.NOTHING,
    "installation.renamed": Subject.NOTHING,
    "installation.logo_set": Subject.NOTHING,
    "installation.logo_removed": Subject.NOTHING,
    "jobs.retried": Subject.NOTHING,
    "backup.exported": Subject.BACKUP,
    "backup.downloaded": Subject.BACKUP,
    "backup.imported": Subject.BACKUP,
    "backup.fetched": Subject.BACKUP,
    "backup.restored": Subject.BACKUP,
    "backup.destination_connected": Subject.DESTINATION,
    "backup.destination_disconnected": Subject.DESTINATION,
}

# Lo borrado ya no existe, y la accion ya lo dice: no se busca su nombre.
DELETIONS = frozenset({"category.deleted", "vehicle_model.deleted"})


@dataclass(frozen=True)
class LoggedAction:
    """Una anotacion de `audit_log`, con su identificador."""

    id: str
    action: str
    target_id: str
    actor_account_id: str | None  # None: una orden del servidor
    workshop_id: str | None
    occurred_at: datetime


def destination_name(target_id: str) -> str | None:
    """`s3:servidor` se ve `s3: servidor`. Sin destino, nada: no habia ninguno."""
    kind, colon, host = target_id.partition(":")
    return f"{kind}: {host}" if colon else None
