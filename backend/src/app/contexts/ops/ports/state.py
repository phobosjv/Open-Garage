"""`estado.db`: junto a las copias y fuera de la base principal (OPS-R011)."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from datetime import datetime
from typing import Protocol

from app.contexts.ops.domain.backup import FailureReason
from app.contexts.ops.domain.destination import Destination, RemotePlace
from app.contexts.ops.domain.request import BackupRequest


class OpsState(Protocol):
    """Los encargos y el destino. La API los deja y `copias` los atiende (ARCH-R004).

    Si no se puede abrir, lanza BackupFailedError(TARGET_UNAVAILABLE). Si el disco esta lleno,
    BackupFailedError(STORAGE_FULL).
    """

    def enqueue(self, request: BackupRequest) -> None:
        """Uno nuevo, pendiente."""

    def enqueue_alone(self, request: BackupRequest) -> bool:
        """Uno nuevo, pendiente, solo si no hay otro pendiente ni en curso. Falso si lo habia.

        Lo mira y lo apunta en la misma transaccion: dos peticiones a la vez no dejan dos.
        """

    def save(self, request: BackupRequest) -> None:
        """Lo apunta como esta, sea nuevo o no."""

    def get(self, request_id: str) -> BackupRequest | None: ...

    def take_next(self, now: datetime) -> BackupRequest | None:
        """El pendiente mas antiguo, ya en curso.

        Nada si no hay, o si ya hay uno en curso (OPS-R010).
        """

    def open_requests(self) -> Sequence[BackupRequest]:
        """Los pendientes y en curso, por orden de llegada."""

    def last_failure(self, since: datetime) -> BackupRequest | None:
        """El ultimo que ha fallado desde ese momento."""

    def remove_finished_before(self, limit: datetime) -> int:
        """Los terminados antes de ese momento. Devuelve cuantos."""

    def destination(self) -> Destination:
        """El destino conectado, o uno sin sitio si no hay. Nunca sus datos de acceso."""

    def save_destination(self, destination: Destination) -> None:
        """Lo que se sabia de lo que hay alli se olvida: es de otro destino, o de ninguno."""

    def record_upload(self, place: RemotePlace, key_fingerprint: str, at: datetime) -> None:
        """Una subida buena, con la clave que uso. Solo si el destino sigue siendo ese: uno
        desconectado a mitad de subir no vuelve."""

    def record_upload_failure(
        self, place: RemotePlace, reason: FailureReason, at: datetime
    ) -> None:
        """Una subida fallida y su motivo. Solo si el destino sigue siendo ese."""

    def record_remote_backups(self, place: RemotePlace, backup_ids: Collection[str]) -> None:
        """Las copias enteras que hay alli, en lugar de las de antes. Solo si el destino sigue
        siendo ese."""

    def remote_backups(self) -> Sequence[str]:
        """Las que habia alli la ultima vez que se miro, la mas reciente primero."""

    def add_remote_deletions(self, names: Collection[str]) -> None:
        """Lo que la rotacion va a quitar en el servidor, para quitarlo tambien en el destino
        (OPS-R006): copias por su nombre y contenidos por su sha256. Cada uno, una vez."""

    def remote_deletions(self) -> Sequence[str]: ...

    def forget_remote_deletions(self, names: Collection[str]) -> None: ...
