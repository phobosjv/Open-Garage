"""Subir documentos, y el tamano maximo que ajusta el `admin` (DOC-R009)."""

from __future__ import annotations

import os
from collections.abc import Collection
from typing import BinaryIO, Unpack

from app.contexts.documents.application.documents import chosen_brands
from app.contexts.documents.domain.document import (
    Document,
    NewDocument,
    RepeatedFileError,
)
from app.contexts.documents.domain.events import DocumentIngested
from app.contexts.documents.domain.settings import (
    MIN_FREE_BYTES,
    DocumentSettings,
)
from app.contexts.documents.ports.files import DocumentFiles
from app.contexts.documents.ports.repositories import DocumentsStore, DocumentsTransaction
from app.shared.audit import AuditEntry
from app.shared.clock import Clock
from app.shared.errors import FileTooLargeError, StorageFullError
from app.shared.principal import Principal, Role

# Lo que ocupan, como mucho, los datos que acompanan al fichero en la peticion.
_FORM_BYTES = 1024 * 1024


class Uploads:
    def __init__(
        self,
        write: DocumentsTransaction,
        read: DocumentsTransaction,
        files: DocumentFiles,
        clock: Clock,
        default_settings: DocumentSettings,
    ) -> None:
        self._write = write
        self._read = read
        self._files = files
        self._clock = clock
        self._default_settings = default_settings

    def settings(self) -> DocumentSettings:
        with self._read() as store:
            return self._current(store)

    def change_settings(self, actor: Principal, settings: DocumentSettings) -> DocumentSettings:
        """Vale para todos los talleres. No afecta a lo que ya esta guardado."""
        actor.require_role(Role.ADMIN)
        with self._write() as store:
            if settings != self._current(store):
                store.settings.save(settings)
                store.audit.record(
                    AuditEntry(
                        "document_settings.changed",
                        "max_upload_mb",
                        actor.account_id,
                        None,
                        self._clock(),
                    )
                )
        return settings

    def ensure_fits(self, request_bytes: int) -> None:
        """Antes de recibirlo, con el tamano que anuncia la peticion entera."""
        self._ensure_allowed(request_bytes - _FORM_BYTES)
        if self._files.free_bytes() - request_bytes < MIN_FREE_BYTES:
            raise StorageFullError

    def upload(
        self,
        actor: Principal,
        content: BinaryIO,
        brand_names: Collection[str] = (),
        **data: Unpack[NewDocument],
    ) -> Document:
        """Primero el fichero y despues sus datos. Si no se llega a anotar, el fichero se borra.

        `brand_names`: las marcas como las escribe quien sube el documento.
        """
        self._ensure_allowed(content.seek(0, os.SEEK_END))
        file_format = self._files.identify(content, data["original_name"])
        stored = self._files.save(content, file_format)
        try:
            now = self._clock()
            with self._write() as store:
                data["brands"] = chosen_brands(store, brand_names)
                document = Document.create(actor.workshop_id, stored, now, **data)
                document.ensure_says_what_for()
                same = store.documents.find_same_file(actor.workshop_id, stored.content_hash)
                if same is not None:
                    raise RepeatedFileError(same, actor.workshop_id)
                document = store.documents.add(document)
                store.events.publish(DocumentIngested(document_id=document.id, occurred_at=now))
        except Exception:
            self._files.delete(stored)
            raise
        if document.file != stored:
            # Otro taller ya tenia ese contenido y se usa el suyo, sin decirlo (DOC-R008).
            self._files.delete(stored)
        return document

    def _ensure_allowed(self, size_bytes: int) -> None:
        settings = self.settings()
        if size_bytes > settings.max_upload_bytes:
            raise FileTooLargeError(settings.max_upload_mb)

    def _current(self, store: DocumentsStore) -> DocumentSettings:
        return store.settings.get() or self._default_settings
