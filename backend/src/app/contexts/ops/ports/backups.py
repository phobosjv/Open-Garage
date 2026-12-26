"""Lo que `ops` pide al disco y a la base de datos para hacer una copia (ARCH-R003)."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Protocol

from app.contexts.ops.domain.backup import Backup, Manifest


@dataclass(frozen=True)
class SourceFile:
    """Un fichero de STORAGE_ROOT, como estaba al recorrerlo."""

    path: str  # relativa a STORAGE_ROOT, con /
    sha256: str
    size: int
    changed_ns: int


class SourceFiles(Protocol):
    """STORAGE_ROOT. Solo se lee."""

    def scan(self, known: Collection[SourceFile]) -> Sequence[SourceFile]:
        """Todos los ficheros. De uno que esta en `known` y no ha cambiado, no se vuelve a leer."""

    def open(self, path: str) -> AbstractContextManager[BinaryIO]:
        """Lanza FileNotFoundError si ya no esta."""


class LiveDatabase(Protocol):
    """La base de datos principal."""

    def size(self) -> int:
        """Lo que ocupa ahora, con lo que aun esta en el WAL."""

    def copy_to(self, target: Path) -> int:
        """Copia en caliente, coherente aunque se escriba a la vez. No bloquea a nadie.

        Devuelve lo que ocupa la copia.
        """

    def schema_revision(self, database: Path) -> str:
        """La de Alembic. Lanza BackupFailedError(DAMAGED) si no la tiene."""

    def is_sound(self, database: Path) -> bool:
        """Pasa `PRAGMA integrity_check`."""


class PendingBackup(Protocol):
    """Una copia que se esta haciendo. Nadie la ve hasta `finish` (OPS-R003)."""

    @property
    def database(self) -> Path:
        """Donde va su base de datos."""

    def add_content(self, content: BinaryIO) -> str:
        """Guarda un contenido en `ficheros/` y devuelve su sha256.

        Es el de lo que ha leido: si el fichero cambia a mitad, guarda una version entera.
        """

    def finish(self, manifest: Manifest) -> None:
        """Escribe su lista y la pone entre las copias, de una vez."""

    def abandon(self) -> None:
        """Borra lo suyo. Los contenidos que ya guardo los quita la rotacion si no se usan."""


class BackupStore(Protocol):
    """Las copias del servidor, en BACKUP_TARGET_PATH.

    Si no se puede escribir alli, lanza BackupFailedError(TARGET_UNAVAILABLE). Si el disco se
    llena a mitad, BackupFailedError(STORAGE_FULL).
    """

    def free_bytes(self) -> int: ...

    def list(self) -> Sequence[Backup]:
        """Las terminadas, la mas antigua primero."""

    def missing_files(self, contents: Mapping[str, str]) -> Collection[str]:
        """De esos contenidos (ruta -> sha256), los sha256 que aun no estan guardados."""

    def begin(self, backup_id: str) -> PendingBackup: ...

    def manifest(self, backup_id: str) -> Manifest: ...

    def remove(self, backup_id: str) -> None:
        """Sale de la lista de una vez. No falla si ya no estaba."""

    def remove_unused_files(self) -> int:
        """Los contenidos que no usa ninguna copia, y devuelve cuantos. Nunca mientras se hace una.

        Lanza BackupFailedError(DAMAGED), sin borrar nada, si no puede leer la lista de una copia.
        """

    def discard_unfinished(self) -> None:
        """Lo que dejo a medias una copia o un borrado cortados."""
