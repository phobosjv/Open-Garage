"""La copia de cada dia, y la rotacion despues (OPS-R001, OPS-R002, OPS-R012)."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta

from app.contexts.ops.application.requests import run_recorded
from app.contexts.ops.application.rotation import RotateBackups
from app.contexts.ops.application.taking import TakeBackup
from app.contexts.ops.domain.backup import Backup, BackupFailedError, BackupOrigin
from app.contexts.ops.domain.request import BackupRequest, RequestKind
from app.contexts.ops.domain.schedule import DailySchedule
from app.contexts.ops.ports.backups import BackupStore
from app.contexts.ops.ports.state import OpsState
from app.shared.clock import Clock

RETRY_AFTER = timedelta(hours=1)


def last_daily(backups: Iterable[Backup]) -> Backup | None:
    """Las hechas a mano no cuentan: la diaria se hace igual."""
    dailies = [each for each in backups if each.origin is BackupOrigin.DAILY]
    return max(dailies, key=lambda backup: backup.created_at, default=None)


class DailyBackups:
    def __init__(
        self,
        schedule: DailySchedule,
        store: BackupStore,
        take: TakeBackup,
        rotate: RotateBackups,
        state: OpsState,
        clock: Clock,
    ) -> None:
        self._schedule = schedule
        self._store = store
        self._take = take
        self._rotate = rotate
        self._state = state
        self._clock = clock
        self._retry_at: datetime | None = None

    def run_if_due(self, now: datetime) -> Backup | None:
        """La hace si toca, y devuelve cual. Si falla, no vuelve a intentarlo hasta pasada una hora.

        Asi un disco lleno no hace intentar una copia cada minuto.
        """
        if self._retry_at is not None and now < self._retry_at:
            return None
        if not self._schedule.is_due(now, last_daily(self._store.list())):
            return None
        try:
            backup = self._run(now)
        except Exception:
            self._retry_at = now + RETRY_AFTER
            raise
        self._retry_at = None
        return backup

    def _run(self, now: datetime) -> Backup:
        """Queda como un encargo: el panel ve si falla, y si se corta (OPS-R011)."""
        request = BackupRequest.new(RequestKind.BACKUP, now).started(now)
        self._state.save(request)
        finished = run_recorded(
            self._state, self._clock, request, lambda: self._take_and_rotate(now)
        )
        if finished.reason is not None:
            raise BackupFailedError(finished.reason)
        return Backup.from_id(str(finished.backup_id))

    def _take_and_rotate(self, now: datetime) -> Backup:
        backup = self._take.run(BackupOrigin.DAILY, now)
        self._rotate.run(now)
        return backup
