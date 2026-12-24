"""Como va la preparacion de cada documento, su version en PDF y volver a intentarla (ING-R009)."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from pathlib import Path
from typing import NamedTuple

from app.contexts.documents.application.documents import visible_document
from app.contexts.documents.domain.document import Document, PdfVersionNotFoundError
from app.contexts.documents.domain.events import ScannedPagesFound
from app.contexts.documents.domain.preparation import (
    Preparation,
    PreparationResult,
    PreparationState,
)
from app.contexts.documents.ports.preparation import DerivedFiles
from app.contexts.documents.ports.repositories import DocumentsTransaction
from app.shared.clock import Clock
from app.shared.principal import Principal

_NOTHING_YET = PreparationResult()


class OpenedPdf(NamedTuple):
    document: Document
    source: Path


class Preparations:
    def __init__(
        self,
        write: DocumentsTransaction,
        read: DocumentsTransaction,
        derived: DerivedFiles,
        clock: Clock,
    ) -> None:
        self._write = write
        self._read = read
        self._derived = derived
        self._clock = clock

    def of(self, actor: Principal, documents: Collection[Document]) -> Mapping[str, Preparation]:
        """Todos de una vez, no documento a documento."""
        ids = [document.id for document in documents]
        with self._read() as store:
            progress = store.queue.progress(ids)
            results = store.preparations.results(actor.workshop_id, ids)
        return {
            each: Preparation.of(
                PreparationState(progress[each].state),
                progress[each].reason,
                results.get(each, _NOTHING_YET),
            )
            for each in ids
        }

    def open_pdf(self, actor: Principal, document_id: str) -> OpenedPdf:
        with self._read() as store:
            document = visible_document(store, actor, document_id)
            results = store.preparations.results(actor.workshop_id, [document_id])
        if not results.get(document_id, _NOTHING_YET).has_pdf:
            raise PdfVersionNotFoundError
        return OpenedPdf(document, self._derived.locate(document_id))

    def retry(self, actor: Principal, document_id: str) -> Document:
        """Lo que haya fallado, y las paginas que no se pudieron leer. Si no, no cambia nada."""
        now = self._clock()
        with self._write() as store:
            document = visible_document(store, actor, document_id)
            document.ensure_belongs_to(actor.workshop_id)
            state = store.queue.progress([document_id])[document_id].state
            store.queue.retry_failed(document_id, now)
            # Mientras se lee no: el OCR las encontraria otra vez en la misma tanda.
            is_going_on = state == PreparationState.PENDING
            if not is_going_on and store.preparations.forget_unreadable(
                actor.workshop_id, document_id
            ):
                store.events.publish(ScannedPagesFound(document_id=document_id, occurred_at=now))
        return document
