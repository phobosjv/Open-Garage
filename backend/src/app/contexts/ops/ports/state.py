"""`estado.db`: junto a las copias y fuera de la base principal (OPS-R011)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from app.contexts.ops.domain.destination import Destination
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

    def save_destination(self, destination: Destination) -> None: ...
