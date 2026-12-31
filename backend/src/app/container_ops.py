"""Composicion de `ops`: las copias de seguridad y el estado del sistema (ARCH-R005).

Va aparte porque container.py no cabia en 400 lineas. Container la hereda: sigue habiendo uno solo.
"""

from __future__ import annotations

from collections.abc import Mapping
from functools import cached_property, partial

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.contexts.identity.adapters.repositories import SqlAuthorNames, SqlWorkshopNames
from app.contexts.identity.application.access import Access
from app.contexts.ops.adapters.admin_actions import OtherNames, admin_log_reading
from app.contexts.ops.adapters.backup_folder import LocalBackupStore
from app.contexts.ops.adapters.database_revision import AlembicRevision
from app.contexts.ops.adapters.destination_files import LocalDestinationSettings
from app.contexts.ops.adapters.disks import LocalDisks
from app.contexts.ops.adapters.exports import LocalExportFolder, RcloneExportPacker
from app.contexts.ops.adapters.heartbeats import SqlHeartbeats, StateHeartbeats
from app.contexts.ops.adapters.imports import LocalImportInbox
from app.contexts.ops.adapters.live_data import (
    LocalSourceFiles,
    LocalStoredFiles,
    SqliteLiveDatabase,
)
from app.contexts.ops.adapters.maintenance_flag import MaintenanceFlag
from app.contexts.ops.adapters.remote import RcloneRemoteBackups, RcloneRemoteMirror
from app.contexts.ops.adapters.restoration_log import SqlInstallLog
from app.contexts.ops.adapters.state_db import SqliteOpsState
from app.contexts.ops.application.admin_actions import AdminActionLog
from app.contexts.ops.application.daily import DailyBackups
from app.contexts.ops.application.destinations import ConnectDestination, ManageDestination
from app.contexts.ops.application.exporting import ExportBackup
from app.contexts.ops.application.fetching import FetchBackup
from app.contexts.ops.application.importing import ImportBackup
from app.contexts.ops.application.panel import BackupPanel
from app.contexts.ops.application.requests import ServeRequests
from app.contexts.ops.application.restoring import RestoreBackup
from app.contexts.ops.application.rotation import RotateBackups
from app.contexts.ops.application.system import Beat, SystemStatus
from app.contexts.ops.application.taking import TakeBackup
from app.contexts.ops.application.uploading import UploadBackups
from app.contexts.ops.domain.destination import key_fingerprint
from app.contexts.ops.domain.schedule import DailySchedule
from app.contexts.ops.domain.system import Place, Service
from app.contexts.ops.ports.accounts import InstallLog
from app.contexts.ops.ports.backups import BackupStore, LiveDatabase
from app.contexts.ops.ports.destination import DestinationSettings, RemoteBackups, RemoteMirror
from app.contexts.ops.ports.maintenance import Maintenance
from app.contexts.ops.ports.state import OpsState
from app.contexts.ops.ports.system import DatabaseRevision, Disks, Heartbeats
from app.contexts.taxonomy.adapters.repositories import SqlCategoryNames
from app.contexts.vehicles.adapters.other_contexts import SqlModelTitles
from app.platform.migrations import migrate
from app.shared.clock import Clock
from app.version import VERSION


class OpsProviders:
    settings: Settings
    clock: Clock

    @property
    def access(self) -> Access:
        """Lo da Container: la contrasena de quien pide restaurar y las sesiones (ARCH-R002)."""
        raise NotImplementedError

    @property
    def session_factory(self) -> sessionmaker[Session]:
        """Lo da Container: la base principal, para anotar en `audit_log`."""
        raise NotImplementedError

    @property
    def engine(self) -> Engine:
        """Lo da Container: la base principal, para ver en que migracion esta."""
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
    def live_database(self) -> LiveDatabase:
        """Restaurar la pone al dia con las mismas migraciones que al arrancar."""
        return SqliteLiveDatabase(self.settings.database_path, partial(migrate, self.settings))

    @cached_property
    def take_backup(self) -> TakeBackup:
        files = LocalSourceFiles(self.settings.storage_root)
        return TakeBackup(self.backup_store, self.live_database, files, VERSION)

    @cached_property
    def install_log(self) -> InstallLog:
        """`audit_log`, para lo que anotan las copias (OPS-R014)."""
        return SqlInstallLog(self.session_factory)

    @cached_property
    def export_packer(self) -> RcloneExportPacker:
        settings = self.settings
        return RcloneExportPacker(self.backup_store, settings.backup_encryption_key, settings.zone)

    @cached_property
    def export_backup(self) -> ExportBackup:
        settings = self.settings
        return ExportBackup(
            self.backup_store,
            self.export_packer,
            LocalExportFolder(settings.backup_target_path),
            self.ops_state,
            self.install_log,
            self.clock,
            settings.zone,
            has_key=settings.has_backup_key,
        )

    @cached_property
    def import_backup(self) -> ImportBackup:
        return ImportBackup(
            self.backup_store,
            self.export_packer,
            LocalImportInbox(self.settings.backup_target_path),
            self.live_database,
            self.ops_state,
            self.install_log,
            self.clock,
            has_key=self.settings.has_backup_key,
        )

    @cached_property
    def restore_backup(self) -> RestoreBackup:
        return RestoreBackup(
            self.backup_store,
            self.live_database,
            LocalStoredFiles(self.settings.storage_root),
            self.take_backup,
            self.maintenance,
            self.access,
            self.install_log,
            self.ops_state,
            self.clock,
        )

    @cached_property
    def destination_settings(self) -> DestinationSettings:
        """Los datos de acceso del destino, en secretos/ (OPS-R007)."""
        return LocalDestinationSettings(self.settings.secrets_path)

    @cached_property
    def manage_destination(self) -> ManageDestination:
        return ManageDestination(
            self.destination_settings,
            self.ops_state,
            self.install_log,
            self.clock,
            has_key=self.settings.has_backup_key,
        )

    @cached_property
    def remote_mirror(self) -> RemoteMirror:
        settings = self.settings
        return RcloneRemoteMirror(settings.secrets_path, settings.backup_encryption_key)

    @cached_property
    def remote_backups(self) -> RemoteBackups:
        settings = self.settings
        return RcloneRemoteBackups(
            settings.secrets_path, settings.backup_encryption_key, settings.backup_target_path
        )

    @cached_property
    def backup_key_fingerprint(self) -> str | None:
        """La huella de la clave del servidor, nunca la clave. Nada si no la hay."""
        key = self.settings.backup_encryption_key
        if key is None or not self.settings.has_backup_key:
            return None
        return key_fingerprint(key.get_secret_value())

    @cached_property
    def connect_destination(self) -> ConnectDestination:
        return ConnectDestination(
            self.destination_settings,
            self.remote_mirror,
            self.ops_state,
            self.install_log,
            self.clock,
            key_fingerprint=self.backup_key_fingerprint,
            remote=self.remote_backups,
        )

    @cached_property
    def upload_backups(self) -> UploadBackups:
        return UploadBackups(
            self.destination_settings,
            self.remote_backups,
            self.backup_store,
            self.ops_state,
            self.clock,
            key_fingerprint=self.backup_key_fingerprint,
        )

    @cached_property
    def fetch_backup(self) -> FetchBackup:
        return FetchBackup(
            self.destination_settings,
            self.remote_backups,
            self.backup_store,
            self.live_database,
            self.ops_state,
            self.install_log,
            self.clock,
            key_fingerprint=self.backup_key_fingerprint,
        )

    @cached_property
    def rotate_backups(self) -> RotateBackups:
        return RotateBackups(self.backup_store, self.settings.zone, self.ops_state)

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
        return ServeRequests(
            self.ops_state,
            self.take_backup,
            self.rotate_backups,
            self.clock,
            self.restore_backup,
            self.export_backup,
            self.import_backup,
            self.connect_destination,
            self.upload_backups,
            self.fetch_backup,
        )

    @cached_property
    def backup_panel(self) -> BackupPanel:
        return BackupPanel(
            self.backup_store,
            self.ops_state,
            self.daily_schedule,
            self.access,
            has_key=self.settings.has_backup_key,
            clock=self.clock,
            key_fingerprint=self.backup_key_fingerprint,
        )

    @cached_property
    def heartbeats(self) -> Mapping[Service, Heartbeats]:
        """El worker late en la base principal, y `copias` en `estado.db` (ADR-0028)."""
        return {
            Service.WORKER: SqlHeartbeats(self.session_factory),
            Service.COPIAS: StateHeartbeats(self.settings.backup_target_path),
        }

    @cached_property
    def disks(self) -> Disks:
        return LocalDisks()

    @cached_property
    def database_revision(self) -> DatabaseRevision:
        return AlembicRevision(self.engine)

    @cached_property
    def system_status(self) -> SystemStatus:
        settings = self.settings
        places = {
            Place.DATABASE: settings.database_path.parent,
            Place.DOCUMENTS: settings.storage_root,
            Place.BACKUPS: settings.backup_target_path,
        }
        return SystemStatus(
            self.heartbeats, self.disks, places, self.database_revision, VERSION, self.clock
        )

    @cached_property
    def worker_beat(self) -> Beat:
        """Mientras se restaura no late: la base se esta cambiando (OPS-R009)."""
        heartbeats = self.heartbeats[Service.WORKER]
        return Beat(heartbeats, Service.WORKER, self.clock, paused=self.maintenance.is_on)

    @cached_property
    def copias_beat(self) -> Beat:
        return Beat(self.heartbeats[Service.COPIAS], Service.COPIAS, self.clock)

    @cached_property
    def admin_action_log(self) -> AdminActionLog:
        """Los nombres de ahora, de cada contexto, en la misma sesion (SYS-R008)."""
        reading = admin_log_reading(
            self.session_factory,
            names_of=lambda db: OtherNames(
                workshops=SqlWorkshopNames(db),
                accounts=SqlAuthorNames(db),
                categories=SqlCategoryNames(db),
                models=SqlModelTitles(db),
            ),
        )
        return AdminActionLog(reading, self.settings.zone)
