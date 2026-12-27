"""Restaurar una copia (ops_spec.md, «Restaurar, paso a paso»; OPS-R008, OPS-R009).

Nada cambia para nadie hasta sustituir la base de datos: antes solo se anaden ficheros. Si algo
falla antes, se quitan; si falla despues, se vuelve a la copia previa. Los datos de antes y los de
la copia nunca quedan mezclados.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass

from app.contexts.ops.application.taking import TakeBackup
from app.contexts.ops.domain.backup import (
    Backup,
    BackupFailedError,
    BackupOrigin,
    FailureReason,
    Manifest,
)
from app.contexts.ops.domain.request import BackupRequest
from app.contexts.ops.ports.accounts import InstallLog, Sessions
from app.contexts.ops.ports.backups import BackupStore, LiveDatabase, StoredFiles
from app.contexts.ops.ports.maintenance import Maintenance
from app.shared.audit import AuditEntry
from app.shared.clock import Clock


@dataclass(frozen=True)
class _Changes:
    """Lo que cambia en STORAGE_ROOT. Se sabe por las dos listas, sin volver a leer nada.

    La copia previa se hace con el mantenimiento puesto: su lista es lo que hay.
    """

    added: Mapping[str, str]  # rutas que no estaban -> sha256
    replaced: Mapping[str, str]  # rutas con otro contenido, como un PDF rehecho (AC-106)
    removed: Collection[str]  # rutas que la copia no usa

    @classmethod
    def between(cls, before: Manifest, restored: Manifest) -> _Changes:
        old, new = before.files, restored.files
        return cls(
            added={path: sha256 for path, sha256 in new.items() if path not in old},
            replaced={
                path: sha256 for path, sha256 in new.items() if path in old and old[path] != sha256
            },
            removed=[path for path in old if path not in new],
        )


class RestoreBackup:
    def __init__(
        self,
        store: BackupStore,
        database: LiveDatabase,
        files: StoredFiles,
        take: TakeBackup,
        maintenance: Maintenance,
        sessions: Sessions,
        log: InstallLog,
        clock: Clock,
    ) -> None:
        self._store = store
        self._database = database
        self._files = files
        self._take = take
        self._maintenance = maintenance
        self._sessions = sessions
        self._log = log
        self._clock = clock

    def run(self, request: BackupRequest) -> Backup:
        """La copia restaurada. Si falla, el motivo; y si no pudo volver atras, sigue en
        mantenimiento: los datos no estan como deberian.
        """
        restored = self._checked(request.backup_id)
        self._maintenance.turn_on()
        before = self._take_previous()
        changes = _Changes.between(before, restored)
        self._add(changes)
        try:
            self._replace(restored, changes, request)
        except Exception:
            self._go_back(before, changes)
            self._maintenance.turn_off()
            raise
        self._maintenance.turn_off()
        return restored.backup

    def _checked(self, backup_id: str | None) -> Manifest:
        """Antes de tocar nada (AC-205, AC-206). Una que ya no esta tampoco se puede restaurar."""
        listed = {backup.id for backup in self._store.list()}
        if backup_id is None or backup_id not in listed:
            raise BackupFailedError(FailureReason.DAMAGED)
        manifest = self._store.manifest(backup_id)
        database = self._store.database_of(backup_id)
        if not self._database.is_sound(database) or self._store.missing_files(manifest.files):
            raise BackupFailedError(FailureReason.DAMAGED)
        if not self._database.knows_revision(self._database.schema_revision(database)):
            raise BackupFailedError(FailureReason.NEWER_VERSION)
        return manifest

    def _take_previous(self) -> Manifest:
        """Con el mantenimiento ya puesto: despues de hacerla nadie cambia nada."""
        try:
            previous = self._take.run(BackupOrigin.BEFORE_RESTORE, self._clock())
            return self._store.manifest(previous.id)
        except Exception:
            self._maintenance.turn_off()
            raise

    def _add(self, changes: _Changes) -> None:
        """Solo anade: la base de antes no usa esas rutas, y nadie ve nada distinto."""
        try:
            self._put(changes.added)
        except Exception:
            self._delete(changes.added)
            self._maintenance.turn_off()
            raise

    def _replace(self, restored: Manifest, changes: _Changes, request: BackupRequest) -> None:
        backup = restored.backup
        self._database.replace_with(self._store.database_of(backup.id))
        self._database.upgrade()
        self._sessions.close_all_sessions()
        self._put(changes.replaced)
        self._delete(changes.removed)
        self._log.record(
            AuditEntry(
                action="backup.restored",
                target_id=backup.id,
                actor_account_id=request.requested_by,
                workshop_id=None,
                occurred_at=self._clock(),
            )
        )

    def _go_back(self, before: Manifest, changes: _Changes) -> None:
        """Los datos de la copia previa, enteros. Poner un fichero que ya estaba no cambia nada."""
        self._database.replace_with(self._store.database_of(before.backup.id))
        touched = [*changes.replaced, *changes.removed]
        self._put({path: before.files[path] for path in touched})
        self._delete(changes.added)

    def _put(self, contents: Mapping[str, str]) -> None:
        for path, sha256 in sorted(contents.items()):
            with self._store.open_content(sha256) as content:
                self._files.put(path, content, sha256)

    def _delete(self, paths: Collection[str]) -> None:
        for path in sorted(paths):
            self._files.delete(path)
