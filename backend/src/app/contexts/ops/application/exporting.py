"""Exportar una copia: lo pide la web y lo hace `copias` (OPS-R005, OPS-R013, OPS-R014).

Solo el `admin`. La exportacion lleva los datos de todos los talleres (WKS-R005).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import tzinfo
from pathlib import Path

from app.contexts.ops.application.panel import label
from app.contexts.ops.domain.backup import Backup, BackupFailedError, FailureReason, has_room
from app.contexts.ops.domain.export import Export, export_bytes
from app.contexts.ops.domain.request import BackupRequest, RequestKind
from app.contexts.ops.ports.accounts import InstallLog
from app.contexts.ops.ports.backups import BackupStore, ExportFolder, ExportPacker
from app.contexts.ops.ports.state import OpsState
from app.shared.audit import AuditEntry
from app.shared.clock import Clock
from app.shared.errors import ConflictError, NotFoundError
from app.shared.principal import Principal, Role


@dataclass(frozen=True)
class CurrentExport:
    export: Export
    label: str  # la de su copia, como se ve en la lista
    path: Path


class ExportBackup:
    def __init__(
        self,
        store: BackupStore,
        packer: ExportPacker,
        folder: ExportFolder,
        state: OpsState,
        log: InstallLog,
        clock: Clock,
        zone: tzinfo,
        *,
        has_key: bool,
    ) -> None:
        self._store = store
        self._packer = packer
        self._folder = folder
        self._state = state
        self._log = log
        self._clock = clock
        self._zone = zone
        self._has_key = has_key

    def request(self, actor: Principal, backup_id: str) -> BackupRequest:
        """La exporta tal cual: para llevarse lo de ahora, antes se hace una copia."""
        actor.require_role(Role.ADMIN)
        # Sin el disco de las copias, hay que decir que falta el disco (AC-202).
        self._store.free_bytes()
        if not self._has_key:
            raise ConflictError("Falta la clave de cifrado en el servidor")
        backup = self._listed_backup(backup_id)
        request = BackupRequest.new(
            RequestKind.EXPORT, self._clock(), requested_by=actor.account_id, backup_id=backup.id
        )
        self._state.enqueue(request)
        return request

    def current(self, actor: Principal) -> CurrentExport:
        """La ultima, si no ha caducado (OPS-R013)."""
        actor.require_role(Role.ADMIN)
        found = self._folder.current()
        if found is None or found.export.is_expired(self._clock()):
            raise NotFoundError("No hay ninguna exportación. Exporta una copia")
        return CurrentExport(found.export, label(found.export.backup, self._zone), found.path)

    def download(self, actor: Principal) -> CurrentExport:
        """Queda anotado quien se la lleva: lleva los datos de todos los talleres (OPS-R014)."""
        current = self.current(actor)
        self._record("backup.downloaded", current.export.backup, actor.account_id)
        return current

    def run(self, request: BackupRequest) -> Backup:
        """En `copias`. La nueva sustituye a la anterior solo si sale bien."""
        if not self._has_key:
            raise BackupFailedError(FailureReason.NO_KEY)
        if request.backup_id is None:
            raise BackupFailedError(FailureReason.DAMAGED)
        backup = Backup.from_id(request.backup_id)
        manifest = self._store.manifest(backup.id)
        if not has_room(self._store.free_bytes(), export_bytes(manifest)):
            raise BackupFailedError(FailureReason.STORAGE_FULL)
        with self._folder.workspace() as workspace:
            file = self._packer.pack(backup, workspace)
            self._folder.keep(file, backup, self._clock())
        self._record("backup.exported", backup, request.requested_by)
        return backup

    def discard_expired(self) -> bool:
        """En `copias`, cada poco: a las 24 horas se borra (OPS-R013). Dice si ha borrado."""
        found = self._folder.current()
        if found is None or not found.export.is_expired(self._clock()):
            return False
        self._folder.remove()
        return True

    def _listed_backup(self, backup_id: str) -> Backup:
        """Solo las de la lista: una que ha rotado ya no esta (AC-214)."""
        found = next((backup for backup in self._store.list() if backup.id == backup_id), None)
        if found is None:
            raise NotFoundError("Esa copia ya no está")
        return found

    def _record(self, action: str, backup: Backup, actor_id: str | None) -> None:
        """De toda la instalacion: sin taller."""
        entry = AuditEntry(
            action=action,
            target_id=backup.id,
            actor_account_id=actor_id,
            workshop_id=None,
            occurred_at=self._clock(),
        )
        self._log.record(entry)
