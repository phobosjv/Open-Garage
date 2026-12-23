"""Repositorio de anotaciones con SQLite real (TEST-R004)."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import pytest
from documents_support import NOW, Garage, a_document, add_model, open_garage, save

from app.container import Container
from app.contexts.documents.domain.annotation import Annotation
from app.contexts.documents.domain.document import Document
from app.contexts.documents.ports.repositories import DocumentsTransaction
from app.shared.errors import NotFoundError
from app.shared.pagination import Page

pytestmark = pytest.mark.usefixtures("no_initial_models")

LATER = NOW + timedelta(hours=1)


@pytest.fixture
def documents(container: Container) -> DocumentsTransaction:
    return container.documents_transaction


@pytest.fixture
def garage(container: Container) -> Garage:
    return open_garage(container, "Norte", add_model(container, "Inventado"))


@pytest.fixture
def document(container: Container, documents: DocumentsTransaction, garage: Garage) -> Document:
    with container.taxonomy_reading() as store:
        category = store.categories.list_page(Page(1)).items[0]
    document = a_document(garage, category.id)
    save(documents, document)
    return document


def _note(garage: Garage, document: Document, text: str, page: int | None = None) -> Annotation:
    return Annotation.create(garage.id, document.id, garage.account_id, NOW, text=text, page=page)


def _add(documents: DocumentsTransaction, *notes: Annotation) -> None:
    with documents() as store:
        for note in notes:
            store.annotations.add(note)


def test_annotation_is_read_as_it_was_saved(
    documents: DocumentsTransaction, garage: Garage, document: Document
) -> None:
    """AC-012."""
    minimum, complete = _note(garage, document, "Uno\n\ndos"), _note(garage, document, "Par", 42)
    _add(documents, minimum, complete)

    with documents() as store:
        assert store.annotations.get(garage.id, minimum.id) == minimum
        assert store.annotations.get(garage.id, complete.id) == complete
        assert store.annotations.get(garage.id, "no-existe") is None


def test_annotations_go_by_page(
    documents: DocumentsTransaction, garage: Garage, document: Document
) -> None:
    """AC-012: delante, las que no tienen pagina. En la misma, de la mas antigua a la ultima."""
    general, first, second, last = (
        _note(garage, document, "general"),
        _note(garage, document, "primera", 9),
        replace(_note(garage, document, "segunda", 9), created_at=LATER),
        _note(garage, document, "ultima", 10),
    )
    _add(documents, last, second, first, general)

    with documents() as store:
        page = store.annotations.list_page(garage.id, document.id, Page())
        other = store.annotations.list_page(garage.id, "no-existe", Page())

    assert (page.items, page.total) == ([general, first, second, last], 4)
    assert (other.items, other.total) == ([], 0)


def test_annotations_written_at_once_are_listed_in_pages(
    documents: DocumentsTransaction, garage: Garage, document: Document
) -> None:
    notes = [_note(garage, document, "igual", 1) for _ in range(5)]
    _add(documents, *notes)

    with documents() as store:
        pages = [
            store.annotations.list_page(garage.id, document.id, Page(2, at)) for at in (0, 2, 4)
        ]

    listed = [note.id for page in pages for note in page.items]
    assert sorted(listed) == sorted(note.id for note in notes)


def test_annotation_can_be_changed_and_deleted(
    documents: DocumentsTransaction, garage: Garage, document: Document
) -> None:
    """AC-013."""
    note, unrelated = _note(garage, document, "Par", 42), _note(garage, document, "Otra")
    _add(documents, note, unrelated)
    changed = note.changed({"text": "El par es 95 Nm", "page": None}, LATER)

    with documents() as store:
        store.annotations.update(changed)
        assert store.annotations.get(garage.id, note.id) == changed

        store.annotations.delete(garage.id, note.id)
        assert store.annotations.list_page(garage.id, document.id, Page()).items == [unrelated]


def test_unknown_annotation_cannot_be_changed_or_deleted(
    documents: DocumentsTransaction, garage: Garage, document: Document
) -> None:
    unknown = _note(garage, document, "Par")

    with pytest.raises(NotFoundError, match="No se encontró la anotación"), documents() as store:
        store.annotations.update(unknown)
    with pytest.raises(NotFoundError, match="No se encontró la anotación"), documents() as store:
        store.annotations.delete(garage.id, unknown.id)
