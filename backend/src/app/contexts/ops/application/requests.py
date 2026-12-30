"""Atender los encargos de la web, de uno en uno y por orden de llegada (OPS-R010, OPS-R012)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from app.contexts.ops.application.destinations import ConnectDestination
from app.contexts.ops.application.fetching import FetchBackup
from app.contexts.ops.application.importing import ImportBackup
from app.contexts.ops.application.restoring import RestoreBackup
from app.contexts.ops.application.rotation import RotateBackups
from app.contexts.ops.application.taking import TakeBackup
from app.contexts.ops.application.uploading import UploadBackups
from app.contexts.ops.domain.backup import Backup, BackupFailedError, BackupOrigin, FailureReason
from app.contexts.ops.domain.request import (
    KEPT_FOR,
    BackupRequest,
    RequestKind,
    RequestStatus,
)
from app.contexts.ops.ports.state import OpsState
from app.shared.clock import Clock

if TYPE_CHECKING:
    # Solo el tipo: exportar lee la etiqueta del panel, y el panel, la diaria, que usa esto.
    from app.contexts.ops.application.exporting import ExportBackup

# Si estado.db no se puede usar, no se vuelve a mirar hasta pasado este tiempo: un disco que no
# esta no debe llenar los registros con un aviso cada pocos segundos.
QUEUE_RETRY_AFTER = timedelta(hours=1)


def run_recorded(
    state: OpsState, clock: Clock, request: BackupRequest, work: Callable[[], Backup | None]
) -> BackupRequest:
    """Hace un encargo ya en curso y apunta como ha ido, con la copia que deje, si deja una.

    Un fallo previsto queda en el encargo, con su motivo. Uno inesperado, tambien, y sigue hacia
    arriba para que su detalle llegue al registro del servidor.
    """
    try:
        backup = work()
    except BackupFailedError as failure:
        finished = request.failed(clock(), failure.reason)
    except Exception:
        state.save(request.failed(clock(), FailureReason.UNEXPECTED_ERROR))
        raise
    else:
        finished = request.done(clock(), None if backup is None else backup.id)
    state.save(finished)
    return finished


class ServeRequests:
    def __init__(
        self,
        state: OpsState,
        take: TakeBackup,
        rotate: RotateBackups,
        clock: Clock,
        restore: RestoreBackup | None = None,
        export: ExportBackup | None = None,
        imports: ImportBackup | None = None,
        connect: ConnectDestination | None = None,
        upload: UploadBackups | None = None,
        fetch: FetchBackup | None = None,
    ) -> None:
        """Sin `restore`, `export`, `imports`, `connect`, `upload` o `fetch`, ese encargo falla como
        uno que no se sabe hacer."""
        self._state = state
        self._take = take
        self._rotate = rotate
        self._clock = clock
        self._restore = restore
        self._export = export
        self._imports = imports
        self._connect = connect
        self._upload = upload
        self._fetch = fetch
        self._retry_at: datetime | None = None

    def recover(self) -> Sequence[BackupRequest]:
        """Al arrancar: el que estaba en curso se corto (AC-107), y una restauracion se deshace o
        se termina (AC-108). Los de hace un mes, fuera.
        """
        cut = [
            self._recovered(request)
            for request in self._state.open_requests()
            if request.status is RequestStatus.RUNNING
        ]
        self._state.remove_finished_before(self._clock() - KEPT_FOR)
        return cut

    def _recovered(self, request: BackupRequest) -> BackupRequest:
        restore = self._restore
        if request.kind is RequestKind.RESTORE and restore is not None:
            return run_recorded(self._state, self._clock, request, lambda: restore.resume(request))
        if request.kind is RequestKind.CONNECT and self._connect is not None:
            self._connect.abandon()
        interrupted = request.failed(self._clock(), FailureReason.INTERRUPTED)
        self._state.save(interrupted)
        return interrupted

    def run_next(self) -> BackupRequest | None:
        """El siguiente, ya terminado, o nada si no hay.

        Si lanza BackupFailedError es que estado.db no se puede usar: el encargo no ha fallado.
        """
        now = self._clock()
        if self._retry_at is not None and now < self._retry_at:
            return None
        try:
            request = self._state.take_next(now)
            finished = None if request is None else self._run(request)
        except BackupFailedError:
            self._retry_at = now + QUEUE_RETRY_AFTER
            raise
        self._retry_at = None
        return finished

    def _run(self, request: BackupRequest) -> BackupRequest:
        return run_recorded(self._state, self._clock, request, lambda: self._work(request))

    def _work(self, request: BackupRequest) -> Backup | None:
        if request.kind is RequestKind.RESTORE and self._restore is not None:
            return self._restore.run(request)
        if request.kind is RequestKind.EXPORT and self._export is not None:
            return self._export.run(request)
        if request.kind is RequestKind.IMPORT and self._imports is not None:
            return self._imports.run(request)
        if request.kind is RequestKind.FETCH and self._fetch is not None:
            return self._fetch.run(request)
        if request.kind is RequestKind.CONNECT and self._connect is not None:
            self._connect.run(request)
            return None
        if request.kind is RequestKind.UPLOAD and self._upload is not None:
            self._upload.run()
            return None
        if request.kind is not RequestKind.BACKUP:
            # Uno que esta version no sabe hacer, dejado por otra mas nueva.
            raise BackupFailedError(FailureReason.UNEXPECTED_ERROR)
        backup = self._take.run(BackupOrigin.MANUAL, self._clock())
        self._rotate.run(self._clock())
        return backup
