"""Composicion de `ops`, las copias de seguridad (ARCH-R005).

Va aparte porque container.py no cabia en 400 lineas. Container la hereda: sigue habiendo uno solo.
"""

from __future__ import annotations

from functools import cached_property

from app.config import Settings
from app.contexts.identity.application.access import Access
from app.contexts.ops.adapters.backup_folder import LocalBackupStore
from app.contexts.ops.adapters.live_data import LocalSourceFiles, SqliteLiveDatabase
from app.contexts.ops.adapters.maintenance_flag import MaintenanceFlag
from app.contexts.ops.adapters.state_db import SqliteOpsState
from app.contexts.ops.application.daily import DailyBackups
from app.contexts.ops.application.panel import BackupPanel
from app.contexts.ops.application.requests import ServeRequests
from app.contexts.ops.application.rotation import RotateBackups
from app.contexts.ops.application.taking import TakeBackup
from app.contexts.ops.domain.schedule import DailySchedule
from app.contexts.ops.ports.backups import BackupStore
from app.contexts.ops.ports.maintenance import Maintenance
from app.contexts.ops.ports.state import OpsState
from app.shared.clock import Clock
from app.shared.version import APP_VERSION


class OpsProviders:
    settings: Settings
    clock: Clock

    @property
    def access(self) -> Access:
        """Lo da Container: comprueba la contrasena de quien pide restaurar (ARCH-R002)."""
        raise NotImplementedError

    @cached_property
    def backup_store(self) -> BackupStore:
        return LocalBackupStore(self.settings.backup_target_path)

    @cached_property
    def ops_state(self) -> OpsState:
        """La API deja aqui los encargos y `copias` los atiende (OPS-R011)."""
        return SqliteOpsState(self.settings.backup_target_path)

    @cached_property
    def maintenance(self) -> Maintenance:
        """Mientras se restaura. La API y el worker lo miran (OPS-R009)."""
        return MaintenanceFlag(self.settings.backup_target_path)

    @cached_property
    def daily_schedule(self) -> DailySchedule:
        return DailySchedule(self.settings.backup_hour, self.settings.zone)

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
        return DailyBackups(
            self.daily_schedule,
            self.backup_store,
            self.take_backup,
            self.rotate_backups,
            self.ops_state,
            self.clock,
        )

    @cached_property
    def serve_requests(self) -> ServeRequests:
        return ServeRequests(self.ops_state, self.take_backup, self.rotate_backups, self.clock)

    @cached_property
    def backup_panel(self) -> BackupPanel:
        return BackupPanel(
            self.backup_store,
            self.ops_state,
            self.daily_schedule,
            self.access,
            has_key=self.settings.has_backup_key,
            clock=self.clock,
        )
