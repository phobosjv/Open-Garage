"""Lo que `documents` pide al disco (ARCH-R003).

Va fuera de la transaccion: el disco no se puede deshacer. Al subir, primero se guarda el fichero
y despues el documento. Al eliminar, al reves. Asi puede sobrar un fichero, pero nunca faltar.
"""

from __future__ import annotations

from contextlib import AbstractContextManager
from pathlib import Path
from typing import BinaryIO, Protocol

from app.contexts.documents.domain.document import FileFormat, StoredFile


class DocumentFiles(Protocol):
    def identify(self, content: BinaryIO, name: str) -> FileFormat:
        """Por el contenido. Lanza ValidationError si no se admite o lleva macros (DOC-R014)."""

    def save(self, content: BinaryIO, file_format: FileFormat) -> StoredFile:
        """Siempre en un fichero nuevo, aunque ya haya otro con el mismo contenido."""

    def locate(self, stored: StoredFile) -> Path: ...

    def read_text(self, stored: StoredFile, max_bytes: int) -> str:
        """El principio de un TXT, en el juego de caracteres con el que se guardo."""

    def without_metadata(self, stored: StoredFile) -> bytes:
        """Una foto, como la reciben los demas talleres (DOC-R016)."""

    def delete(self, stored: StoredFile) -> None:
        """No falla si ya no estaba."""

    def free_bytes(self) -> int: ...

    def temporary_folder(self) -> AbstractContextManager[Path]:
        """Fuera del almacen. Se borra al terminar. Lanza StorageFullError si queda poco sitio."""
