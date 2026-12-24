"""Como va la preparacion de cada documento, y volver a intentarla (ING-R009)."""

from __future__ import annotations

from collections.abc import Collection, Mapping

from app.contexts.documents.application.documents import visible_document
from app.contexts.documents.domain.document import Document
from app.contexts.documents.domain.preparation import (
    Preparation,
    PreparationResult,
    PreparationState,
)
from app.contexts.documents.ports.repositories import DocumentsTransaction
from app.shared.clock import Clock
from app.shared.principal import Principal

_NOTHING_YET = PreparationResult()


class Preparations:
    def __init__(
        self, write: DocumentsTransaction, read: DocumentsTransaction, clock: Clock
    ) -> None:
        self._write = write
        self._read = read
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

    def retry(self, actor: Principal, document_id: str) -> Document:
        """Si no habia fallado, no cambia nada."""
        with self._write() as store:
            document = visible_document(store, actor, document_id)
            document.ensure_belongs_to(actor.workshop_id)
            store.queue.retry_failed(document_id, self._clock())
        return document
