"""La copia de cada dia, y la rotacion despues (OPS-R001, OPS-R002, OPS-R012)."""

from __future__ import annotations

from datetime import datetime, timedelta

from app.contexts.ops.application.rotation import RotateBackups
from app.contexts.ops.application.taking import TakeBackup
from app.contexts.ops.domain.backup import Backup, BackupOrigin
from app.contexts.ops.domain.schedule import DailySchedule
from app.contexts.ops.ports.backups import BackupStore

RETRY_AFTER = timedelta(hours=1)


class DailyBackups:
    def __init__(
        self,
        schedule: DailySchedule,
        store: BackupStore,
        take: TakeBackup,
        rotate: RotateBackups,
    ) -> None:
        self._schedule = schedule
        self._store = store
        self._take = take
        self._rotate = rotate
        self._retry_at: datetime | None = None

    def run_if_due(self, now: datetime) -> Backup | None:
        """La hace si toca, y devuelve cual. Si falla, no vuelve a intentarlo hasta pasada una hora.

        Asi un disco lleno no hace intentar una copia cada minuto.
        """
        if self._retry_at is not None and now < self._retry_at:
            return None
        if not self._schedule.is_due(now, self._last_daily()):
            return None
        try:
            backup = self._take.run(BackupOrigin.DAILY, now)
        except Exception:
            self._retry_at = now + RETRY_AFTER
            raise
        self._retry_at = None
        self._rotate.run(now)
        return backup

    def _last_daily(self) -> Backup | None:
        dailies = [each for each in self._store.list() if each.origin is BackupOrigin.DAILY]
        return max(dailies, key=lambda backup: backup.created_at, default=None)
