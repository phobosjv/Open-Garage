"""El destino de las copias fuera del servidor: S3 o SFTP (ADR-0025, OPS-R007, OPS-R015).

Lo elige el `admin` en el panel. Sus datos se guardan para probarlos, y los prueba `copias`, que los
pone en lugar de los que habia solo si van.
"""

from __future__ import annotations

from app.contexts.ops.domain.backup import BackupFailedError, FailureReason
from app.contexts.ops.domain.destination import (
    Destination,
    RemotePlace,
    Values,
    key_folder,
    remote_settings,
)
from app.contexts.ops.domain.request import BackupRequest, RequestKind
from app.contexts.ops.ports.accounts import InstallLog
from app.contexts.ops.ports.destination import DestinationSettings, RemoteBackups, RemoteMirror
from app.contexts.ops.ports.state import OpsState
from app.shared.audit import AuditEntry
from app.shared.clock import Clock
from app.shared.errors import ConflictError
from app.shared.principal import Principal, Role

# En `audit_log` solo va un identificador: el de un destino es su tipo y su servidor.
NO_DESTINATION = "sin-destino"


def audit_target(place: RemotePlace | None) -> str:
    """Nunca los datos de acceso (OPS-R014)."""
    return NO_DESTINATION if place is None else f"{place.kind.value}:{place.host}"


class ManageDestination:
    def __init__(
        self,
        settings: DestinationSettings,
        state: OpsState,
        log: InstallLog,
        clock: Clock,
        *,
        has_key: bool,
    ) -> None:
        self._settings = settings
        self._state = state
        self._log = log
        self._clock = clock
        self._has_key = has_key

    def request_connect(self, actor: Principal, kind: str, values: Values) -> BackupRequest:
        """Deja el encargo `connect`. Si algo no vale, no se guarda nada.

        Sin clave no se sube nada (OPS-R005): no tiene sentido probar un destino.
        """
        actor.require_role(Role.ADMIN)
        if not self._has_key:
            raise ConflictError("Falta la clave de cifrado en el servidor")
        settings = remote_settings(kind, values)
        open_requests = self._state.open_requests()
        if any(request.kind is RequestKind.CONNECT for request in open_requests):
            raise ConflictError("Ya se está probando otro destino. Espera a que termine")
        self._settings.save_new(settings)
        request = BackupRequest.new(
            RequestKind.CONNECT, self._clock(), requested_by=actor.account_id
        )
        try:
            self._state.enqueue(request)
        except BaseException:
            # Sin encargo, nadie los va a probar: no deben quedarse.
            self._settings.discard_new()
            raise
        return request

    def request_upload(self, actor: Principal) -> BackupRequest:
        """«Subir ahora»: deja el encargo `upload`, que hace `copias` en su turno (OPS-R010)."""
        actor.require_role(Role.ADMIN)
        if not self._has_key:
            raise ConflictError("Falta la clave de cifrado en el servidor")
        if not self._state.destination().connected:
            raise ConflictError("No hay ningún destino conectado")
        request = BackupRequest.new(
            RequestKind.UPLOAD, self._clock(), requested_by=actor.account_id
        )
        self._state.enqueue(request)
        return request

    def disconnect(self, actor: Principal) -> None:
        """Borra los datos de acceso. En el destino no se borra nada (AC-012).

        Primero el estado: si no se puede apuntar, no se ha borrado nada y se dice.
        """
        actor.require_role(Role.ADMIN)
        previous = self._state.destination()
        self._state.save_destination(Destination())
        self._settings.remove()
        self._log.record(
            _entry("backup.destination_disconnected", previous.place, actor.account_id, self._clock)
        )


class ConnectDestination:
    """En `copias`, el encargo `connect`: probar el destino nuevo y, si va, quedarse con el."""

    def __init__(
        self,
        settings: DestinationSettings,
        mirror: RemoteMirror,
        state: OpsState,
        log: InstallLog,
        clock: Clock,
        *,
        key_fingerprint: str | None,
        remote: RemoteBackups | None = None,
    ) -> None:
        """`key_fingerprint`, el de la clave del servidor, o nada si no la hay. Sin `remote`, no
        se mira que copias hay alli."""
        self._settings = settings
        self._mirror = mirror
        self._state = state
        self._log = log
        self._clock = clock
        self._key_fingerprint = key_fingerprint
        self._remote = remote

    def run(self, request: BackupRequest) -> None:
        """Si falla, sus datos se borran y el destino que habia sigue igual (OPS-R015)."""
        try:
            place = self._connect()
        except BaseException:
            self._settings.discard_new()
            raise
        self._log.record(
            _entry("backup.destination_connected", place, request.requested_by, self._clock)
        )

    def abandon(self) -> None:
        """Al arrancar `copias`, si se corto a mitad de probarlo: nadie lo va a terminar."""
        self._settings.discard_new()

    def _connect(self) -> RemotePlace:
        """Sin sus datos, se desconecto entretanto: no hay nada que probar.

        Un destino nuevo empieza sin subidas ni fallos: no se trae nada del anterior. De lo que
        hay alli se mira la lista antes de quedarse con el: subir tambien la necesita.
        """
        fingerprint = self._key_fingerprint
        if fingerprint is None:
            raise BackupFailedError(FailureReason.NO_KEY)
        settings = self._settings.new()
        if settings is None:
            raise BackupFailedError(FailureReason.NOT_CONNECTED)
        folder = key_folder(fingerprint)
        self._mirror.try_out(settings, folder)
        remote = self._remote
        remote_backups = [] if remote is None else remote.list_backups(settings, folder)
        if not self._settings.promote_new():
            raise BackupFailedError(FailureReason.NOT_CONNECTED)
        self._state.save_destination(Destination.connected_to(settings.place, fingerprint))
        self._state.record_remote_backups(settings.place, remote_backups)
        return settings.place


def _entry(
    action: str, place: RemotePlace | None, actor_id: str | None, clock: Clock
) -> AuditEntry:
    """De toda la instalacion: sin taller."""
    return AuditEntry(
        action=action,
        target_id=audit_target(place),
        actor_account_id=actor_id,
        workshop_id=None,
        occurred_at=clock(),
    )
