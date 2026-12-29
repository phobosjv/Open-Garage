"""Rotar: borrar las copias que sobran y lo que ya no usa ninguna (OPS-R002).

Lo que se borra en el servidor se apunta antes, para borrarlo tambien en el destino al subir
(OPS-R006). Si no se pudiera apuntar, no se borra: lo que sigue alli tendria datos que ya no deben
estar en ninguna copia (DATA-R014).
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from datetime import datetime, tzinfo

from app.contexts.ops.domain.backup import Backup
from app.contexts.ops.domain.retention import backups_to_remove
from app.contexts.ops.ports.backups import BackupStore
from app.contexts.ops.ports.state import OpsState


class RotateBackups:
    def __init__(self, store: BackupStore, zone: tzinfo, state: OpsState | None = None) -> None:
        """Sin `state`, no se apunta nada para el destino."""
        self._store = store
        self._zone = zone
        self._state = state

    def run(self, now: datetime) -> Sequence[Backup]:
        """Nunca mientras se hace una copia: sus ficheros aun no estan en ninguna lista.

        Se apunta aunque no haya destino: si se vuelve a conectar al mismo, tambien se borra alli
        lo que roto entretanto.
        """
        removed = backups_to_remove(self._store.list(), now, self._zone)
        self._note([backup.id for backup in removed])
        for backup in removed:
            self._store.remove(backup.id)
        unused = self._store.unused_files()
        self._note(unused)
        self._store.remove_files(unused)
        return removed

    def _note(self, names: Collection[str]) -> None:
        if self._state is not None and names:
            self._state.add_remote_deletions(names)
