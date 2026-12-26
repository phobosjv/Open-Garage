"""Composicion de `ops`, las copias de seguridad (ARCH-R005).

Va aparte porque container.py no cabia en 400 lineas. Container la hereda: sigue habiendo uno solo.
"""

from __future__ import annotations

from functools import cached_property

from app.config import Settings
from app.contexts.ops.adapters.backup_folder import LocalBackupStore
from app.contexts.ops.adapters.live_data import LocalSourceFiles, SqliteLiveDatabase
from app.contexts.ops.application.daily import DailyBackups
from app.contexts.ops.application.rotation import RotateBackups
from app.contexts.ops.application.taking import TakeBackup
from app.contexts.ops.domain.schedule import DailySchedule
from app.contexts.ops.ports.backups import BackupStore
from app.shared.version import APP_VERSION


class OpsProviders:
    settings: Settings

    @cached_property
    def backup_store(self) -> BackupStore:
        return LocalBackupStore(self.settings.backup_target_path)

    @cached_property
    def take_backup(self) -> TakeBackup:
        database = SqliteLiveDatabase(self.settings.database_path)
        files = LocalSourceFiles(self.settings.storage_root)
        return TakeBackup(self.backup_store, database, files, APP_VERSION)

    @cached_property
    def rotate_backups(self) -> RotateBackups:
        return RotateBackups(self.backup_store, self.settings.zone)

    @cached_property
    def daily_backups(self) -> DailyBackups:
        schedule = DailySchedule(self.settings.backup_hour, self.settings.zone)
        return DailyBackups(schedule, self.backup_store, self.take_backup, self.rotate_backups)
