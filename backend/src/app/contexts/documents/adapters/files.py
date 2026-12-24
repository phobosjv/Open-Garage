"""Los ficheros de los documentos, en el almacen del disco (ADR-0003)."""

from __future__ import annotations

import codecs
import hashlib
import os
from contextlib import AbstractContextManager
from pathlib import Path
from typing import BinaryIO

from app.contexts.documents.adapters import file_formats, photo_metadata
from app.contexts.documents.domain.document import FileFormat, StoredFile
from app.platform.filestore import FileStore
from app.platform.programs import temporary_folder
from app.shared.ids import new_id

_CHUNK_BYTES = 1024 * 1024
_CHARSET = "; charset="
_BYTE_ORDER_MARK = "\ufeff"
_OFFICE = "application/vnd.openxmlformats-officedocument"
_MEDIA_TYPES = {
    FileFormat.PDF: "application/pdf",
    FileFormat.JPG: "image/jpeg",
    FileFormat.PNG: "image/png",
    FileFormat.WEBP: "image/webp",
    FileFormat.TXT: "text/plain",
    FileFormat.DOCX: f"{_OFFICE}.wordprocessingml.document",
    FileFormat.XLSX: f"{_OFFICE}.spreadsheetml.sheet",
}


class LocalDocumentFiles:
    def __init__(self, store: FileStore) -> None:
        self._store = store

    def identify(self, content: BinaryIO, name: str) -> FileFormat:
        return file_formats.identify(content, name)

    def save(self, content: BinaryIO, file_format: FileFormat) -> StoredFile:
        """El nombre no lleva nada de lo que escribio la persona (DATA-R002).

        Lleva su identificador para que eliminar un documento no borre el fichero que otra
        persona esta subiendo con el mismo contenido.
        """
        content_hash, file_id = _sha256(content), new_id()
        path = self._store.relative_path_for(f"{content_hash}-{file_id}", file_format)
        media_type = _media_type(content, file_format)
        self._store.write(path, content)
        return StoredFile(
            id=file_id,
            content_hash=content_hash,
            relative_path=path,
            format=file_format,
            media_type=media_type,
            size_bytes=content.seek(0, os.SEEK_END),
        )

    def locate(self, stored: StoredFile) -> Path:
        return self._store.resolve(stored.relative_path)

    def read_text(self, stored: StoredFile, max_bytes: int) -> str:
        _, _, charset = stored.media_type.partition(_CHARSET)
        with self.locate(stored).open("rb") as file:
            content = file.read(max_bytes)
        # Si el corte cae en mitad de una letra, la deja fuera.
        text = codecs.getincrementaldecoder(charset)("replace").decode(content)
        return text.removeprefix(_BYTE_ORDER_MARK)

    def without_metadata(self, stored: StoredFile) -> bytes:
        return photo_metadata.without_metadata(self.locate(stored).read_bytes(), stored.format)

    def delete(self, stored: StoredFile) -> None:
        self._store.delete(stored.relative_path)

    def free_bytes(self) -> int:
        return self._store.free_bytes()

    def temporary_folder(self) -> AbstractContextManager[Path]:
        return temporary_folder()


def _sha256(content: BinaryIO) -> str:
    content.seek(0)
    digest = hashlib.sha256()
    while chunk := content.read(_CHUNK_BYTES):
        digest.update(chunk)
    return digest.hexdigest()


def _media_type(content: BinaryIO, file_format: FileFormat) -> str:
    """Sin el juego de caracteres, el navegador lo adivina y puede cambiar las tildes."""
    media_type = _MEDIA_TYPES[file_format]
    if file_format is FileFormat.TXT:
        return f"{media_type}{_CHARSET}{file_formats.detect_charset(content)}"
    return media_type
