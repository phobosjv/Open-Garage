"""Las versiones en PDF de los Word y Excel, en el mismo disco que los originales.

La ruta sale del identificador del documento. No del fichero, que pueden usar dos talleres: el
segundo veria al instante que otro ya lo tenia (WKS-R004).
"""

from __future__ import annotations

from pathlib import Path

from app.contexts.documents.domain.settings import MIN_FREE_BYTES
from app.platform.filestore import FileStore
from app.shared.errors import StorageFullError


class LocalDerivedFiles:
    def __init__(self, store: FileStore) -> None:
        self._store = store

    def save(self, document_id: str, pdf: Path) -> None:
        if self._store.free_bytes() - pdf.stat().st_size < MIN_FREE_BYTES:
            raise StorageFullError
        with pdf.open("rb") as content:
            self._store.replace(_path_of(document_id), content)

    def locate(self, document_id: str) -> Path:
        return self._store.resolve(_path_of(document_id))

    def delete(self, document_id: str) -> None:
        self._store.delete(_path_of(document_id))


def _path_of(document_id: str) -> str:
    return f"derived/{document_id[:2]}/{document_id}.pdf"
