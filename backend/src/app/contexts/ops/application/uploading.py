"""Subir las copias al destino: tras cada copia nueva, y a la hora si falla (OPS-R006, OPS-R012).

Cuando toca se decide mirando el estado, y no lo que se acaba de hacer: asi vale igual para la
diaria, para una hecha a mano y tras reiniciar `copias`.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from datetime import datetime, timedelta

from app.contexts.ops.domain.backup import (
    Backup,
    BackupFailedError,
    BackupOrigin,
    FailureReason,
    NotABackupIdError,
)
from app.contexts.ops.domain.destination import (
    Destination,
    RemotePlace,
    RemoteSettings,
    key_folder,
)
from app.contexts.ops.domain.request import BackupRequest, RequestKind
from app.contexts.ops.ports.backups import BackupStore
from app.contexts.ops.ports.destination import DestinationSettings, RemoteBackups
from app.contexts.ops.ports.state import OpsState
from app.shared.clock import Clock

RETRY_AFTER = timedelta(hours=1)
# La lista de una copia de alli que no se puede leer: no se sabe que usa. Otro fallo, como no
# llegar, hace fallar la subida.
_UNREADABLE = frozenset({FailureReason.DAMAGED, FailureReason.REMOTE_NOT_FOUND})


def upload_due(destination: Destination, latest: Backup | None, now: datetime) -> bool:
    """Hay una copia mas nueva que la ultima subida buena, y no ha fallado una en la ultima hora.

    Un destino recien conectado no tiene ninguna subida: le toca en cuanto haya una copia.
    """
    uploaded = destination.last_upload_at
    if latest is None or (uploaded is not None and latest.created_at <= uploaded):
        return False
    failed = destination.last_failure_at
    if failed is None or (uploaded is not None and failed <= uploaded):
        return True
    return now >= failed + RETRY_AFTER


class UploadBackups:
    def __init__(
        self,
        settings: DestinationSettings,
        remote: RemoteBackups,
        store: BackupStore,
        state: OpsState,
        clock: Clock,
        *,
        key_fingerprint: str | None,
    ) -> None:
        """`key_fingerprint`, el de la clave del servidor, o nada si no la hay."""
        self._settings = settings
        self._remote = remote
        self._store = store
        self._state = state
        self._clock = clock
        self._key_fingerprint = key_fingerprint

    def queue_if_due(self, now: datetime) -> BackupRequest | None:
        """Deja el encargo `upload` si toca, con destino y clave y sin otro esperando."""
        destination = self._state.destination()
        if not destination.connected or self._key_fingerprint is None:
            return None
        # Una traida no se vuelve a subir: sus datos ya estan alli.
        uploaded = [
            each for each in self._store.list() if each.origin is not BackupOrigin.FROM_DRIVE
        ]
        latest = max(uploaded, key=lambda backup: backup.created_at, default=None)
        if not upload_due(destination, latest, now):
            return None
        if any(request.kind is RequestKind.UPLOAD for request in self._state.open_requests()):
            return None
        request = BackupRequest.new(RequestKind.UPLOAD, now)
        self._state.enqueue(request)
        return request

    def run(self) -> None:
        """Sube, mira lo que hay alli y borra lo que roto. Como ha ido queda en el destino, si
        sigue siendo ese."""
        place = self._state.destination().place
        if place is None:
            raise BackupFailedError(FailureReason.NOT_CONNECTED)
        try:
            fingerprint, remote_backups = self._upload(place)
        except BackupFailedError as failure:
            self._state.record_upload_failure(place, failure.reason, self._clock())
            raise
        except Exception:
            self._state.record_upload_failure(place, FailureReason.UNEXPECTED_ERROR, self._clock())
            raise
        self._state.record_upload(place, fingerprint, self._clock())
        self._state.record_remote_backups(place, remote_backups)

    def _upload(self, place: RemotePlace) -> tuple[str, Sequence[str]]:
        """Con otra clave, en otra carpeta: lo de antes no se abre con ella (AC-111)."""
        fingerprint = self._key_fingerprint
        if fingerprint is None:
            raise BackupFailedError(FailureReason.NO_KEY)
        settings = self._settings.current()
        if settings is None or settings.place != place:
            raise BackupFailedError(FailureReason.NOT_CONNECTED)
        folder = key_folder(fingerprint)
        self._remote.upload(settings, folder)
        there = self._remote.list_backups(settings, folder)
        deleted = self._delete_there(settings, folder, there)
        return fingerprint, [backup_id for backup_id in there if backup_id not in deleted]

    def _delete_there(
        self, settings: RemoteSettings, folder: str, there: Sequence[str]
    ) -> Collection[str]:
        """Lo que roto aqui, salvo lo que usa una copia que solo esta alli: la aplicacion no la
        borra nunca, y se romperia (OPS-R006). Devuelve lo borrado."""
        names = self._state.remote_deletions()
        gone = self._gone(names)
        used = self._used_only_there(settings, folder, there, gone)
        waiting: set[str] = set()
        if used is None:
            # No se sabe que usan: esta vez ningun contenido. Siguen apuntados para la siguiente.
            waiting = {name for name in gone if not _is_backup(name)}
        spared = waiting if used is None else used
        deleted = [name for name in gone if name not in spared]
        self._remote.delete(settings, folder, deleted)
        self._state.forget_remote_deletions([name for name in names if name not in waiting])
        return set(deleted)

    def _used_only_there(
        self, settings: RemoteSettings, folder: str, there: Sequence[str], gone: Sequence[str]
    ) -> set[str] | None:
        """Los contenidos de las copias que estan alli y no aqui, ni se van a borrar. Nada si la
        lista de una no se puede leer. Si no se borra ningun contenido, no hace falta mirarlo."""
        if all(_is_backup(name) for name in gone):
            return set()
        here = {backup.id for backup in self._store.list()}
        used: set[str] = set()
        for backup_id in there:
            if backup_id in here or backup_id in gone:
                continue
            try:
                manifest = self._remote.manifest(settings, folder, backup_id)
            except BackupFailedError as failure:
                if failure.reason not in _UNREADABLE:
                    raise
                return None
            used.update(manifest.files.values())
        return used

    def _gone(self, names: Sequence[str]) -> Sequence[str]:
        """Los que ya no estan en el servidor. Uno que vuelve a estar no se borra alli: puede ser
        un contenido que usa una copia nueva.

        Un nombre es el de una copia o el sha256 de un contenido: una copia no esta entre los
        contenidos, y un contenido no esta en la lista de copias.
        """
        if not names:
            return []
        listed = {backup.id for backup in self._store.list()}
        missing = self._store.missing_files({name: name for name in names})
        return [name for name in names if name in missing and name not in listed]


def _is_backup(name: str) -> bool:
    """El de una copia, y no el sha256 de un contenido."""
    try:
        Backup.from_id(name)
    except NotABackupIdError:
        return False
    return True
