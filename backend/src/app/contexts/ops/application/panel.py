"""Lo que la pantalla «Copias de seguridad» pide a la API. Todo, solo el `admin` (ops_spec.md)."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import datetime, tzinfo

from app.contexts.ops.application.daily import last_daily
from app.contexts.ops.domain.backup import Backup, BackupFailedError, FailureReason
from app.contexts.ops.domain.destination import Destination
from app.contexts.ops.domain.request import FAILURE_SHOWN_FOR, BackupRequest, RequestKind
from app.contexts.ops.domain.schedule import DailySchedule
from app.contexts.ops.ports.accounts import PasswordCheck
from app.contexts.ops.ports.backups import BackupStore
from app.contexts.ops.ports.state import OpsState
from app.shared.clock import Clock
from app.shared.errors import ConflictError, NotFoundError, ValidationError
from app.shared.pagination import Page, PagedResult
from app.shared.principal import Principal, Role


def label(backup: Backup, zone: tzinfo) -> str:
    """La fecha y la hora en la del servidor: como se ve en la lista y se escribe al restaurar."""
    return backup.created_at.astimezone(zone).strftime("%Y-%m-%d %H:%M")


@dataclass(frozen=True)
class ListedBackup:
    backup: Backup
    label: str
    bytes: int | None  # nada si su lista no se puede leer: la copia se ve igual
    in_drive: bool  # tambien en el destino, segun la ultima vez que se miro


@dataclass(frozen=True, kw_only=True)
class BackupStatus:
    has_key: bool
    key_changed: bool
    free_bytes: int
    next_daily_at: datetime
    last_backup: ListedBackup | None
    destination: Destination
    remote_backups: Sequence[str]  # en el destino, la mas reciente primero
    requests: Sequence[BackupRequest]
    last_failure: BackupRequest | None


class BackupPanel:
    def __init__(
        self,
        store: BackupStore,
        state: OpsState,
        schedule: DailySchedule,
        passwords: PasswordCheck,
        *,
        has_key: bool,
        clock: Clock,
        key_fingerprint: str | None = None,
    ) -> None:
        """`key_fingerprint`, el de la clave del servidor, para ver si ha cambiado."""
        self._store = store
        self._state = state
        self._schedule = schedule
        self._passwords = passwords
        self._has_key = has_key
        self._clock = clock
        self._key_fingerprint = key_fingerprint

    def status(self, actor: Principal) -> BackupStatus:
        actor.require_role(Role.ADMIN)
        now = self._clock()
        backups = self._store.list()
        latest = max(backups, key=lambda backup: backup.created_at, default=None)
        destination = self._state.destination()
        remote = self._remote_backups(destination)
        return BackupStatus(
            has_key=self._has_key,
            key_changed=self._key_changed(destination),
            free_bytes=self._store.free_bytes(),
            next_daily_at=self._schedule.next_at(now, last_daily(backups)),
            last_backup=None if latest is None else self._listed(latest, remote),
            destination=destination,
            remote_backups=remote,
            requests=self._state.open_requests(),
            last_failure=self._state.last_failure(now - FAILURE_SHOWN_FOR),
        )

    def list_backups(self, actor: Principal, page: Page) -> PagedResult[ListedBackup]:
        """La mas reciente primero."""
        actor.require_role(Role.ADMIN)
        backups = sorted(self._store.list(), key=lambda backup: backup.created_at, reverse=True)
        shown = backups[page.offset : page.offset + page.limit]
        # Sin copias que ver no hace falta estado.db: sin el disco, la lista sale vacia (AC-202).
        remote = self._remote_backups(self._state.destination()) if shown else []
        return PagedResult([self._listed(backup, remote) for backup in shown], len(backups))

    def request_backup(self, actor: Principal) -> BackupRequest:
        """La hace `copias` en cuanto termine lo que tenga delante (OPS-R010)."""
        actor.require_role(Role.ADMIN)
        request = BackupRequest.new(
            RequestKind.BACKUP, self._clock(), requested_by=actor.account_id
        )
        self._state.enqueue(request)
        return request

    def request_restore(
        self, actor: Principal, backup_id: str, *, password: str, confirmation: str
    ) -> BackupRequest:
        """La hace `copias` (OPS-R008, OPS-R009). Nada se apunta si algo no cuadra.

        La fecha va antes que la contrasena: un descuido con la fecha no gasta un intento.
        """
        actor.require_role(Role.ADMIN)
        # Sin el disco de las copias, la lista sale vacia: hay que decir que falta el disco, y no
        # que falta la copia. free_bytes lo comprueba (AC-202).
        self._store.free_bytes()
        backup = self._listed_backup(backup_id)
        if confirmation.strip() != label(backup, self._schedule.zone):
            raise ValidationError(
                "Escribe la fecha y la hora de la copia, como se ven en la lista",
                {"fields": ["confirmation"]},
            )
        if not self._passwords.confirm_password(actor, password):
            raise ValidationError("La contraseña no es correcta", {"fields": ["password"]})
        request = BackupRequest.new(
            RequestKind.RESTORE, self._clock(), requested_by=actor.account_id, backup_id=backup.id
        )
        if not self._state.enqueue_alone(request):
            raise ConflictError("Hay otro encargo pendiente o en curso. Espera a que termine")
        return request

    def request(self, actor: Principal, request_id: str) -> BackupRequest:
        actor.require_role(Role.ADMIN)
        request = self._state.get(request_id)
        if request is None:
            raise NotFoundError("Ese encargo ya no está")
        return request

    def _key_changed(self, destination: Destination) -> bool:
        """Lo subido con la clave de antes no se abre con la de ahora (AC-111). Se deja de decir
        tras la siguiente subida, que va a otra carpeta."""
        uploaded_with = destination.key_fingerprint
        current = self._key_fingerprint
        return (
            destination.connected
            and None not in (uploaded_with, current)
            and uploaded_with != current
        )

    def _remote_backups(self, destination: Destination) -> Sequence[str]:
        """Lo de alli, segun la ultima vez que se miro. Con otra clave no se abre: hasta la
        siguiente subida, que va a otra carpeta, no se muestra nada (AC-111)."""
        if self._key_changed(destination):
            return []
        return self._state.remote_backups()

    def _listed_backup(self, backup_id: str) -> Backup:
        """Solo las de la lista: una a medias no esta, y una que ha rotado ya no (AC-214)."""
        found = next((backup for backup in self._store.list() if backup.id == backup_id), None)
        if found is None:
            raise NotFoundError("Esa copia ya no está")
        return found

    def _listed(self, backup: Backup, remote: Collection[str]) -> ListedBackup:
        return ListedBackup(
            backup=backup,
            label=label(backup, self._schedule.zone),
            bytes=self._bytes(backup),
            in_drive=backup.id in remote,
        )

    def _bytes(self, backup: Backup) -> int | None:
        try:
            return self._store.manifest(backup.id).bytes
        except BackupFailedError as failure:
            if failure.reason is not FailureReason.DAMAGED:
                raise
            return None
