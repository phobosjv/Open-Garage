"""El destino de las copias: sus datos de acceso en secretos/, y el destino en si (ADR-0025)."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from typing import Protocol

from app.contexts.ops.domain.backup import Manifest
from app.contexts.ops.domain.destination import RemoteSettings
from app.contexts.ops.ports.backups import PendingBackup


class DestinationSettings(Protocol):
    """Fuera de la base de datos, de las copias y de los registros. Ninguna respuesta los lleva
    (OPS-R007)."""

    def save_new(self, settings: RemoteSettings) -> None:
        """Los de un destino que se va a probar. Sustituyen a otros que se estuvieran probando."""

    def new(self) -> RemoteSettings | None:
        """Los que se van a probar, o nada si ya no estan: se desconecto entretanto."""

    def current(self) -> RemoteSettings | None:
        """Los del destino conectado, o nada si no hay."""

    def promote_new(self) -> bool:
        """Los que se probaron pasan a ser los del destino, de una vez. Falso si ya no estaban."""

    def discard_new(self) -> None:
        """Solo los que se iban a probar: los del destino que hay siguen."""

    def remove(self) -> None:
        """Los del destino que hay y los del que se prueba."""


class RemoteMirror(Protocol):
    """Probar un destino nuevo, cifrado: S3 o SFTP. Detras esta rclone (ARCH-R003).

    Un fallo previsto lanza BackupFailedError con su motivo, nunca con lo que dijo el destino
    (OPS-R012).
    """

    def try_out(self, settings: RemoteSettings, folder: str) -> None:
        """Escribe, lee y borra un fichero de prueba en `folder`, cifrado como todo (OPS-R015)."""


class RemoteBackups(Protocol):
    """Las copias en el destino: las mismas carpetas que en el servidor, cifradas (OPS-R005).

    `folder` es la de la clave, dentro de la del destino. Los fallos, como en RemoteMirror.
    """

    def upload(self, settings: RemoteSettings, folder: str) -> None:
        """Lo que aun no esta alli. Una copia queda entera alli cuando llega su lista."""

    def delete(self, settings: RemoteSettings, folder: str, names: Collection[str]) -> None:
        """Solo esos: copias por su nombre y contenidos por su sha256 (OPS-R006). Los que no
        estan, no fallan."""

    def list_backups(self, settings: RemoteSettings, folder: str) -> Sequence[str]:
        """Las copias enteras que hay alli, las que tienen su lista, la mas reciente primero.
        Si alli aun no hay nada, ninguna."""

    def manifest(self, settings: RemoteSettings, folder: str, backup_id: str) -> Manifest:
        """La lista de una copia de alli. REMOTE_NOT_FOUND si no esta, y DAMAGED si no se
        entiende o es la de otra copia."""

    def fetch(
        self,
        settings: RemoteSettings,
        folder: str,
        backup_id: str,
        contents: Collection[str],
        into: PendingBackup,
    ) -> None:
        """Trae su base de datos a `into.database` y esos contenidos, por su sha256, a `into`.
        DAMAGED si falta algo, o si un contenido no es el que dice su nombre."""
