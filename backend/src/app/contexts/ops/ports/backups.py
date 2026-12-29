"""Lo que `ops` pide al disco, a la base de datos y a rclone para las copias (ARCH-R003)."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import BinaryIO, Protocol

from app.contexts.ops.domain.backup import Backup, Manifest
from app.contexts.ops.domain.export import Export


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

    def knows_revision(self, revision: str) -> bool:
        """Si esta version de la aplicacion la conoce. Si no, es de una mas nueva."""

    def replace_with(self, source: Path) -> None:
        """La sustituye entera, de una vez, con la copia de SQLite (OPS-R009)."""

    def upgrade(self) -> None:
        """La pone al dia con las migraciones. Si no puede, BackupFailedError(MIGRATION_FAILED)."""


class StoredFiles(Protocol):
    """STORAGE_ROOT al restaurar: solo se escribe con el mantenimiento puesto (OPS-R009)."""

    def put(self, path: str, content: BinaryIO, sha256: str) -> None:
        """Lo pone en esa ruta, de una vez, sustituyendo al que hubiera.

        Si lo leido no da ese sha256, no lo pone y lanza BackupFailedError(DAMAGED). Si no cabe,
        BackupFailedError(STORAGE_FULL).
        """

    def delete(self, path: str) -> None:
        """No falla si ya no estaba."""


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

    def manifest_file(self, backup_id: str) -> Path:
        """Su lista, tal cual: va dentro de lo que se exporta."""

    def database_of(self, backup_id: str) -> Path:
        """Su base de datos, para comprobarla y restaurarla."""

    def open_content(self, sha256: str) -> AbstractContextManager[BinaryIO]:
        """Un contenido guardado. Lanza BackupFailedError(DAMAGED) si no esta."""

    def remove(self, backup_id: str) -> None:
        """Sale de la lista de una vez. No falla si ya no estaba."""

    def unused_files(self) -> Collection[str]:
        """El sha256 de los contenidos que no usa ninguna copia. Nunca mientras se hace una.

        Lanza BackupFailedError(DAMAGED) si no puede leer la lista de una copia: no se sabe que usa.
        """

    def remove_files(self, contents: Collection[str]) -> None:
        """Esos contenidos, por su sha256. No falla si alguno ya no estaba."""

    def discard_unfinished(self) -> None:
        """Lo que dejo a medias una copia o un borrado cortados."""


class ExportPacker(Protocol):
    """Una copia en un solo fichero, cifrado con BACKUP_ENCRYPTION_KEY (OPS-R005)."""

    def pack(self, backup: Backup, target: Path) -> Path:
        """Lo deja en la carpeta `target` y devuelve su ruta.

        Si no hay clave, BackupFailedError(NO_KEY); si falta un contenido, DAMAGED; si el disco se
        llena, STORAGE_FULL. La clave no aparece en ningun registro ni en la linea de ordenes.
        """

    def unpack(self, source: Path, into: PendingBackup) -> Manifest:
        """Lo descifra al vuelo y guarda en `into` su base de datos y sus contenidos.

        Devuelve la lista que trae, sin comprobar que esten todos sus contenidos. Comprueba cada uno
        con su sha256. Si no es de esta clave, BackupFailedError(WRONG_KEY); si no es una
        exportacion, NOT_AN_EXPORT; si esta danado, DAMAGED. Nada sin cifrar queda fuera de `into`.
        """


@dataclass(frozen=True)
class ExportFile:
    export: Export
    path: Path


class ExportFolder(Protocol):
    """`exportacion/`: solo la ultima exportacion (OPS-R013)."""

    def workspace(self) -> AbstractContextManager[Path]:
        """Una carpeta vacia donde hacer la nueva. Se borra al salir; si se corta, al arrancar."""

    def keep(self, file: Path, backup: Backup, finished_at: datetime) -> None:
        """La pone como la ultima y borra la anterior. Si se corta, queda una de las dos."""

    def current(self) -> ExportFile | None:
        """La ultima, aunque haya caducado. Nada si no hay ninguna."""

    def remove(self) -> None:
        """No falla si no habia."""


@dataclass(frozen=True)
class WaitingImport:
    path: Path
    bytes: int


class IncomingFile(Protocol):
    """Un fichero que esta llegando a `entrada/`. Nadie lo ve hasta `keep`."""

    def write(self, data: bytes) -> None:
        """Si el disco se llena, BackupFailedError(STORAGE_FULL)."""

    def keep(self) -> None:
        """Pasa a ser el que espera a importarse, de una vez. Sustituye al que hubiera."""

    def discard(self) -> None:
        """Lo borra. No falla si ya no estaba."""


class ImportInbox(Protocol):
    """`entrada/`: el fichero importado, hasta que `copias` lo convierte en una copia."""

    def receive(self) -> IncomingFile: ...

    def waiting(self) -> WaitingImport | None:
        """El que espera, ya entero. Nada si no hay."""

    def remove_waiting(self) -> None:
        """Al terminar de importarlo, salga bien o mal. No falla si no habia."""

    def remove_partial(self) -> None:
        """Lo que dejo una subida cortada. Al arrancar `copias`."""
