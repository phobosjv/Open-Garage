"""Lo que un taller escribe sobre un documento, suyo o compartido (DOC-R006, DOC-R015).

Primero hay que ver el documento: si deja de compartirse, sus anotaciones tampoco se alcanzan.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple, Unpack

from app.contexts.documents.application.documents import visible_document
from app.contexts.documents.domain.annotation import (
    Annotation,
    AnnotationChanges,
    AnnotationNotFoundError,
    NewAnnotation,
)
from app.contexts.documents.ports.repositories import DocumentsStore, DocumentsTransaction
from app.shared.clock import Clock
from app.shared.pagination import Page, PagedResult
from app.shared.principal import Principal


class SignedAnnotation(NamedTuple):
    annotation: Annotation
    # El nombre de usuario de quien la escribio.
    author: str


class Annotations:
    def __init__(
        self, write: DocumentsTransaction, read: DocumentsTransaction, clock: Clock
    ) -> None:
        self._write = write
        self._read = read
        self._clock = clock

    def list_page(
        self, actor: Principal, document_id: str, page: Page
    ) -> PagedResult[SignedAnnotation]:
        with self._read() as store:
            visible_document(store, actor, document_id)
            found = store.annotations.list_page(actor.workshop_id, document_id, page)
            return PagedResult(_signed(store, found.items), found.total)

    def add(
        self, actor: Principal, document_id: str, **data: Unpack[NewAnnotation]
    ) -> SignedAnnotation:
        with self._write() as store:
            visible_document(store, actor, document_id)
            annotation = Annotation.create(
                actor.workshop_id, document_id, actor.account_id, self._clock(), **data
            )
            store.annotations.add(annotation)
            return _signed(store, [annotation])[0]

    def change(
        self, actor: Principal, document_id: str, annotation_id: str, changes: AnnotationChanges
    ) -> SignedAnnotation:
        with self._write() as store:
            before = _find(store, actor, document_id, annotation_id)
            before.ensure_changeable_by(actor)
            after = before.changed(changes, self._clock())
            if after != before:
                store.annotations.update(after)
            return _signed(store, [after])[0]

    def delete(self, actor: Principal, document_id: str, annotation_id: str) -> None:
        """Para siempre: es un texto corto, sin papelera (DATA-R005)."""
        with self._write() as store:
            _find(store, actor, document_id, annotation_id).ensure_deletable_by(actor)
            store.annotations.delete(actor.workshop_id, annotation_id)


def _find(
    store: DocumentsStore, actor: Principal, document_id: str, annotation_id: str
) -> Annotation:
    visible_document(store, actor, document_id)
    annotation = store.annotations.get(actor.workshop_id, annotation_id)
    if annotation is None or annotation.document_id != document_id:
        raise AnnotationNotFoundError
    return annotation


def _signed(store: DocumentsStore, annotations: Sequence[Annotation]) -> list[SignedAnnotation]:
    names = store.authors.of({each.author_id for each in annotations})
    return [SignedAnnotation(each, names[each.author_id]) for each in annotations]
