"""Hacer una copia (OPS-R003, OPS-R004).

Los ficheros se recorren dos veces: antes y despues de copiar la base de datos. Lo que la base
usa existia en una de las dos, porque al subir se guarda el fichero antes que el documento y al
eliminar se borra despues. Asi no falta ninguno, aunque alguien suba o borre a mitad.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta

from app.contexts.ops.domain.backup import (
    Backup,
    BackupFailedError,
    BackupOrigin,
    FailureReason,
    Manifest,
    has_room,
)
from app.contexts.ops.ports.backups import (
    BackupStore,
    LiveDatabase,
    PendingBackup,
    SourceFile,
    SourceFiles,
)


class TakeBackup:
    def __init__(
        self, store: BackupStore, database: LiveDatabase, files: SourceFiles, app_version: str
    ) -> None:
        self._store = store
        self._database = database
        self._files = files
        self._app_version = app_version

    def run(self, origin: BackupOrigin, now: datetime) -> Backup:
        """Sin ninguna transaccion abierta mientras copia ficheros (PERS-R002)."""
        backup = self._new_backup(origin, now)
        before = self._files.scan(())
        self._check_room(before, self._database.size())
        pending = self._store.begin(backup.id)
        try:
            secured = self._secure(pending, before)
            database_bytes = self._database.copy_to(pending.database)
            if not self._database.is_sound(pending.database):
                raise BackupFailedError(FailureReason.DAMAGED)
            after = self._files.scan(before)
            self._check_room(after, 0)
            secured |= self._secure(pending, after)
            pending.finish(self._manifest(backup, pending, secured, database_bytes))
        except Exception:
            pending.abandon()
            raise
        return backup

    def _new_backup(self, origin: BackupOrigin, now: datetime) -> Backup:
        """Cada una con su nombre: si ya hay una de ese segundo, la siguiente."""
        backup = Backup(origin, now)
        latest = max((each.created_at for each in self._store.list()), default=None)
        if latest is not None and backup.created_at <= latest:
            return Backup(origin, latest + timedelta(seconds=1))
        return backup

    def _check_room(self, files: Sequence[SourceFile], other_bytes: int) -> None:
        """Antes de escribir nada (OPS-R004)."""
        missing = self._store.missing_files({each.path: each.sha256 for each in files})
        sizes = {each.sha256: each.size for each in files if each.sha256 in missing}
        if not has_room(self._store.free_bytes(), sum(sizes.values()) + other_bytes):
            raise BackupFailedError(FailureReason.STORAGE_FULL)

    def _secure(
        self, pending: PendingBackup, files: Sequence[SourceFile]
    ) -> dict[str, tuple[str, int]]:
        """Ruta -> (sha256, tamano) de lo que queda guardado. Uno que ya no esta, no cuenta."""
        missing = set(self._store.missing_files({each.path: each.sha256 for each in files}))
        secured: dict[str, tuple[str, int]] = {}
        for each in files:
            if each.sha256 not in missing:
                secured[each.path] = (each.sha256, each.size)
                continue
            try:
                with self._files.open(each.path) as content:
                    sha256 = pending.add_content(content)
            except FileNotFoundError:
                continue
            missing.discard(sha256)
            secured[each.path] = (sha256, each.size)
        return secured

    def _manifest(
        self,
        backup: Backup,
        pending: PendingBackup,
        secured: dict[str, tuple[str, int]],
        database_bytes: int,
    ) -> Manifest:
        files_bytes = sum(size for _, size in secured.values())
        return Manifest(
            backup=backup,
            app_version=self._app_version,
            schema_revision=self._database.schema_revision(pending.database),
            files={path: sha256 for path, (sha256, _) in sorted(secured.items())},
            bytes=files_bytes + database_bytes,
        )
