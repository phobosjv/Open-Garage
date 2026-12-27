"""Importar una copia exportada: la sube la web y `copias` la convierte en copia (ops_contracts.md).

Solo el `admin`. Lleva los datos de todos los talleres (WKS-R005). Restaurarla es otro paso.
"""

from __future__ import annotations

from app.contexts.ops.domain.backup import (
    Backup,
    BackupFailedError,
    BackupOrigin,
    FailureReason,
    has_room,
)
from app.contexts.ops.domain.export import ENCRYPTED_START, imported_manifest, looks_encrypted
from app.contexts.ops.domain.request import BackupRequest, RequestKind
from app.contexts.ops.ports.accounts import InstallLog
from app.contexts.ops.ports.backups import (
    BackupStore,
    ExportPacker,
    ImportInbox,
    IncomingFile,
    LiveDatabase,
)
from app.contexts.ops.ports.state import OpsState
from app.shared.audit import AuditEntry
from app.shared.clock import Clock
from app.shared.errors import ConflictError, StorageFullError, ValidationError
from app.shared.principal import Principal, Role

# Mientras llega, cada cuanto se mira otra vez si cabe lo que falta (OPS-R004): el disco se
# comparte, y en ese rato otros pueden llenarlo.
ROOM_CHECK_BYTES = 256 * 1024 * 1024


class ImportBackup:
    def __init__(
        self,
        store: BackupStore,
        packer: ExportPacker,
        inbox: ImportInbox,
        database: LiveDatabase,
        state: OpsState,
        log: InstallLog,
        clock: Clock,
        *,
        has_key: bool,
    ) -> None:
        self._store = store
        self._packer = packer
        self._inbox = inbox
        self._database = database
        self._state = state
        self._log = log
        self._clock = clock
        self._has_key = has_key

    def receive(self, actor: Principal, announced_bytes: int) -> ReceivingImport:
        """Antes de leer el fichero. `announced_bytes`, lo que dice la peticion que ocupa."""
        actor.require_role(Role.ADMIN)
        # Sin el disco de las copias, hay que decir que falta el disco (AC-202).
        free = self._store.free_bytes()
        if not self._has_key:
            raise ConflictError("Falta la clave de cifrado en el servidor")
        if self._import_pending():
            raise ConflictError("Ya hay un fichero esperando a importarse. Espera a que termine")
        if not has_room(free, announced_bytes):
            raise StorageFullError("el fichero")
        return ReceivingImport(
            self._inbox, self._store, self._state, self._clock, actor, announced_bytes
        )

    def run(self, request: BackupRequest) -> Backup:
        """En `copias`. El fichero se borra al terminar, salga bien o mal (AC-209)."""
        try:
            backup = self._import()
        finally:
            self._inbox.remove_waiting()
        entry = AuditEntry(
            action="backup.imported",
            target_id=backup.id,
            actor_account_id=request.requested_by,
            workshop_id=None,
            occurred_at=self._clock(),
        )
        self._log.record(entry)
        return backup

    def clean_inbox(self) -> None:
        """Al arrancar `copias`: lo que dejo una subida cortada, y el fichero que nadie va a
        importar porque su encargo se corto.
        """
        self._inbox.remove_partial()
        if not self._import_pending():
            self._inbox.remove_waiting()

    def _import(self) -> Backup:
        if not self._has_key:
            raise BackupFailedError(FailureReason.NO_KEY)
        source = self._inbox.waiting()
        if source is None:
            # Solo si alguien lo ha borrado a mano.
            raise BackupFailedError(FailureReason.UNEXPECTED_ERROR)
        # Ocupa como mucho lo que el fichero cifrado. Lo que ya hay en el servidor no se repite.
        if not has_room(self._store.free_bytes(), source.bytes):
            raise BackupFailedError(FailureReason.STORAGE_FULL)
        backup = Backup(BackupOrigin.IMPORTED, self._clock())
        pending = self._store.begin(backup.id)
        try:
            original = self._packer.unpack(source.path, pending)
            if self._store.missing_files(original.files) or not self._database.is_sound(
                pending.database
            ):
                raise BackupFailedError(FailureReason.DAMAGED)
            pending.finish(imported_manifest(original, backup.created_at))
        except BaseException:
            pending.abandon()
            raise
        return backup

    def _import_pending(self) -> bool:
        return any(each.kind is RequestKind.IMPORT for each in self._state.open_requests())


class ReceivingImport:
    """Un fichero que esta llegando. Nada se escribe hasta ver que lo cifro rclone (API-R005)."""

    def __init__(
        self,
        inbox: ImportInbox,
        store: BackupStore,
        state: OpsState,
        clock: Clock,
        actor: Principal,
        announced_bytes: int,
    ) -> None:
        self._inbox = inbox
        self._store = store
        self._state = state
        self._clock = clock
        self._requested_by = actor.account_id
        self._announced = announced_bytes
        self._start = bytearray()
        self._file: IncomingFile | None = None
        self._written = 0
        self._next_check = ROOM_CHECK_BYTES

    def write(self, data: bytes) -> None:
        if self._file is None:
            self._start += data
            if len(self._start) < len(ENCRYPTED_START):
                return
            if not looks_encrypted(bytes(self._start)):
                raise _not_an_export()
            self._file = self._inbox.receive()
            data, self._start = bytes(self._start), bytearray()
        self._file.write(data)
        self._written += len(data)
        if self._written >= self._next_check:
            self._next_check += ROOM_CHECK_BYTES
            if not has_room(self._store.free_bytes(), max(self._announced - self._written, 0)):
                raise StorageFullError("el fichero")

    def finish(self) -> BackupRequest:
        """Ya ha llegado entero: queda esperando a `copias`."""
        if self._file is None:
            raise _not_an_export()
        self._file.keep()
        request = BackupRequest.new(
            RequestKind.IMPORT, self._clock(), requested_by=self._requested_by
        )
        self._state.enqueue(request)
        return request

    def discard(self) -> None:
        """Si algo falla mientras llega. No queda nada de el."""
        if self._file is not None:
            self._file.discard()


def _not_an_export() -> ValidationError:
    return ValidationError(
        "Ese fichero no es una copia exportada de Open Garage", {"fields": ["file"]}
    )
