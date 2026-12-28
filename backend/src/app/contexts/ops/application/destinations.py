"""El destino de las copias fuera del servidor: S3 o SFTP (ADR-0025, OPS-R007, OPS-R015).

Lo elige el `admin` en el panel. Sus datos se guardan para probarlos, y los prueba `copias`, que los
pone en lugar de los que habia solo si van.
"""

from __future__ import annotations

from app.contexts.ops.domain.destination import (
    Destination,
    RemotePlace,
    Values,
    remote_settings,
)
from app.contexts.ops.domain.request import BackupRequest, RequestKind
from app.contexts.ops.ports.accounts import InstallLog
from app.contexts.ops.ports.destination import DestinationSettings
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

    def disconnect(self, actor: Principal) -> None:
        """Borra los datos de acceso. En el destino no se borra nada (AC-012).

        Primero el estado: si no se puede apuntar, no se ha borrado nada y se dice.
        """
        actor.require_role(Role.ADMIN)
        previous = self._state.destination()
        self._state.save_destination(Destination())
        self._settings.remove()
        entry = AuditEntry(
            action="backup.destination_disconnected",
            target_id=audit_target(previous.place),
            actor_account_id=actor.account_id,
            workshop_id=None,
            occurred_at=self._clock(),
        )
        self._log.record(entry)
