"""Traer una copia del destino al servidor: la pide la web y la trae `copias` (AC-011).

Solo el `admin`. Lleva los datos de todos los talleres (WKS-R005). Restaurarla es otro paso. Lo
que ya hay en el servidor no se baja.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from app.contexts.ops.domain.backup import (
    Backup,
    BackupFailedError,
    BackupOrigin,
    FailureReason,
    Manifest,
    has_room,
)
from app.contexts.ops.domain.destination import RemoteSettings, key_folder
from app.contexts.ops.domain.request import BackupRequest, RequestKind
from app.contexts.ops.ports.accounts import InstallLog
from app.contexts.ops.ports.backups import BackupStore, LiveDatabase
from app.contexts.ops.ports.destination import DestinationSettings, RemoteBackups
from app.contexts.ops.ports.state import OpsState
from app.shared.audit import AuditEntry
from app.shared.clock import Clock
from app.shared.errors import ConflictError, NotFoundError
from app.shared.principal import Principal, Role


class FetchBackup:
    def __init__(
        self,
        settings: DestinationSettings,
        remote: RemoteBackups,
        store: BackupStore,
        database: LiveDatabase,
        state: OpsState,
        log: InstallLog,
        clock: Clock,
        *,
        key_fingerprint: str | None,
    ) -> None:
        """`key_fingerprint`, el de la clave del servidor, o nada si no la hay."""
        self._settings = settings
        self._remote = remote
        self._store = store
        self._database = database
        self._state = state
        self._log = log
        self._clock = clock
        self._key_fingerprint = key_fingerprint

    def request(self, actor: Principal, backup_id: str) -> BackupRequest:
        """«Traer al servidor»: deja el encargo `fetch`, con el nombre que la copia tiene alli.

        Solo una de la ultima lista que se vio alli. Con otra clave, esa lista no se abre (AC-111).
        """
        actor.require_role(Role.ADMIN)
        if self._key_fingerprint is None:
            raise ConflictError("Falta la clave de cifrado en el servidor")
        destination = self._state.destination()
        if not destination.connected:
            raise ConflictError("No hay ningún destino conectado")
        same_key = destination.key_fingerprint == self._key_fingerprint
        if not same_key or backup_id not in self._state.remote_backups():
            raise NotFoundError("Esa copia no está en el destino")
        request = BackupRequest.new(
            RequestKind.FETCH, self._clock(), requested_by=actor.account_id, backup_id=backup_id
        )
        self._state.enqueue(request)
        return request

    def run(self, request: BackupRequest) -> Backup:
        """En `copias`. La copia traida lleva la fecha de hoy y caduca a los 2 dias, como una
        importada: la de sus datos queda en el registro, con el nombre que tenia alli."""
        remote_id = request.backup_id
        if remote_id is None:
            raise BackupFailedError(FailureReason.UNEXPECTED_ERROR)
        backup = self._fetch(remote_id)
        entry = AuditEntry(
            action="backup.fetched",
            target_id=remote_id,
            actor_account_id=request.requested_by,
            workshop_id=None,
            occurred_at=self._clock(),
        )
        self._log.record(entry)
        return backup

    def _fetch(self, remote_id: str) -> Backup:
        settings, folder = self._where()
        original = self._remote.manifest(settings, folder, remote_id)
        # Lo que ocupa la copia entera es lo mas que puede hacer falta (OPS-R004).
        if not has_room(self._store.free_bytes(), original.bytes):
            raise BackupFailedError(FailureReason.STORAGE_FULL)
        missing = self._store.missing_files(original.files)
        backup = Backup(BackupOrigin.FROM_DRIVE, self._clock())
        pending = self._store.begin(backup.id)
        try:
            self._remote.fetch(settings, folder, remote_id, missing, pending)
            self._check(original, pending.database)
            pending.finish(replace(original, backup=backup))
        except BaseException:
            pending.abandon()
            raise
        return backup

    def _where(self) -> tuple[RemoteSettings, str]:
        """El destino conectado y la carpeta de la clave de ahora."""
        fingerprint = self._key_fingerprint
        if fingerprint is None:
            raise BackupFailedError(FailureReason.NO_KEY)
        place = self._state.destination().place
        settings = self._settings.current()
        if place is None or settings is None or settings.place != place:
            raise BackupFailedError(FailureReason.NOT_CONNECTED)
        return settings, key_folder(fingerprint)

    def _check(self, original: Manifest, database: Path) -> None:
        """Esta todo lo que usa, y su base de datos esta sana."""
        if self._store.missing_files(original.files) or not self._database.is_sound(database):
            raise BackupFailedError(FailureReason.DAMAGED)
