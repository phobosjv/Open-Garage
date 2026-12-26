"""Rotar: borrar las copias que sobran y lo que ya no usa ninguna (OPS-R002)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, tzinfo

from app.contexts.ops.domain.backup import Backup
from app.contexts.ops.domain.retention import backups_to_remove
from app.contexts.ops.ports.backups import BackupStore


class RotateBackups:
    def __init__(self, store: BackupStore, zone: tzinfo) -> None:
        self._store = store
        self._zone = zone

    def run(self, now: datetime) -> Sequence[Backup]:
        """Nunca mientras se hace una copia: sus ficheros aun no estan en ninguna lista."""
        removed = backups_to_remove(self._store.list(), now, self._zone)
        for backup in removed:
            self._store.remove(backup.id)
        self._store.remove_unused_files()
        return removed
