"""Un encargo a `copias`: lo que pide la web, o la copia diaria (ops_contracts.md, «Encargos»)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum

from app.contexts.ops.domain.backup import FailureReason
from app.shared.ids import new_id

# Los terminados no llevan datos de nadie: a los 30 dias se borran.
KEPT_FOR = timedelta(days=30)
# Hasta cuando se ve un fallo en el panel.
FAILURE_SHOWN_FOR = timedelta(days=7)


class RequestKind(StrEnum):
    BACKUP = "backup"
    UPLOAD = "upload"
    EXPORT = "export"
    FETCH = "fetch"
    RESTORE = "restore"
    CONNECT = "connect"
    IMPORT = "import"


class RequestStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class RequestStepError(ValueError):
    """Un paso que no toca, como terminar uno que no ha empezado."""


@dataclass(frozen=True, kw_only=True)
class BackupRequest:
    id: str
    kind: RequestKind
    requested_at: datetime
    requested_by: str | None = None  # la cuenta del `admin`; nadie en la diaria
    backup_id: str | None = None
    status: RequestStatus = RequestStatus.PENDING
    reason: FailureReason | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    # Hasta donde llego una restauracion: si se corta, `copias` sabe al arrancar si deshacerla o
    # terminarla (AC-108). Solo avanza.
    previous_backup_id: str | None = None  # su copia previa, ya hecha
    replacing_database: bool = False  # ya se empezo a sustituir la base de datos

    @classmethod
    def new(
        cls,
        kind: RequestKind,
        now: datetime,
        *,
        requested_by: str | None = None,
        backup_id: str | None = None,
    ) -> BackupRequest:
        return cls(
            id=new_id(),
            kind=kind,
            requested_at=now,
            requested_by=requested_by,
            backup_id=backup_id,
        )

    @property
    def is_open(self) -> bool:
        """Pendiente o en curso: el panel lo ensena y la pantalla sigue preguntando."""
        return self.status in (RequestStatus.PENDING, RequestStatus.RUNNING)

    def started(self, now: datetime) -> BackupRequest:
        self._require(RequestStatus.PENDING)
        return replace(self, status=RequestStatus.RUNNING, started_at=now)

    def done(self, now: datetime, backup_id: str | None = None) -> BackupRequest:
        """`backup_id`, la copia que ha dejado, si deja una."""
        self._require(RequestStatus.RUNNING)
        return replace(
            self,
            status=RequestStatus.DONE,
            finished_at=now,
            backup_id=backup_id or self.backup_id,
        )

    def failed(self, now: datetime, reason: FailureReason) -> BackupRequest:
        self._require(RequestStatus.RUNNING)
        return replace(self, status=RequestStatus.FAILED, finished_at=now, reason=reason)

    def with_previous(self, backup_id: str) -> BackupRequest:
        """La restauracion ya tiene su copia previa: hasta aqui no ha cambiado nada."""
        self._require_restoring()
        return replace(self, previous_backup_id=backup_id)

    def replacing(self) -> BackupRequest:
        """Va a sustituir la base: desde aqui, un corte se termina, no se deshace."""
        self._require_restoring()
        if self.previous_backup_id is None:
            raise RequestStepError("Sin copia previa no se sustituye la base de datos")
        return replace(self, replacing_database=True)

    def _require_restoring(self) -> None:
        if self.kind is not RequestKind.RESTORE:
            raise RequestStepError(f"Un encargo {self.kind.value} no restaura")
        self._require(RequestStatus.RUNNING)

    def _require(self, status: RequestStatus) -> None:
        if self.status is not status:
            raise RequestStepError(f"El encargo esta {self.status.value}")
