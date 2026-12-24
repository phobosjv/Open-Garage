"""El texto de los documentos con SQLite real (TEST-R004), y de un solo taller (TEST-R010)."""

from __future__ import annotations

from typing import NamedTuple

import pytest
from documents_support import NOW, Garage, Saved, a_document, add_model, open_garage, save

from app.container import Container
from app.contexts.documents.domain.document import Document
from app.contexts.documents.domain.preparation import (
    Engine,
    PageText,
    PreparationResult,
    PreparedText,
    TextOrigin,
    TextSource,
)
from app.contexts.documents.ports.repositories import DocumentsTransaction
from app.shared.pagination import Page

pytestmark = pytest.mark.usefixtures("no_initial_models")

NATIVE = TextSource(TextOrigin.NATIVE, Engine("pdftotext", "25.03"), NOW)
OCR = TextSource(TextOrigin.OCR, Engine("tesseract", "5.5.0"), NOW)
CHUNK = ("position", "text", "origin", "engine", "engine_version", "extracted_at")


class Shelf(NamedTuple):
    garage: Garage
    document: Document


@pytest.fixture
def documents(container: Container) -> DocumentsTransaction:
    return container.documents_transaction


@pytest.fixture
def shelves(container: Container, documents: DocumentsTransaction) -> tuple[Shelf, Shelf]:
    """Dos talleres con el mismo fichero, cada uno el suyo."""
    model = add_model(container, "Inventado")
    with container.taxonomy_reading() as store:
        category = store.categories.list_page(Page(1)).items[0].id
    garages = [open_garage(container, name, model) for name in ("Norte", "Sur")]
    north, south = (Shelf(garage, a_document(garage, category)) for garage in garages)
    save(documents, north.document, south.document)
    return north, south


@pytest.fixture
def north(shelves: tuple[Shelf, Shelf]) -> Shelf:
    return shelves[0]


@pytest.fixture
def south(shelves: tuple[Shelf, Shelf]) -> Shelf:
    return shelves[1]


def a_page(position: int, text: str, source: TextSource | None = NATIVE) -> PageText:
    return PageText(position=position, text=text, source=source)


def waiting(position: int) -> PageText:
    return PageText(position=position)


def prepare(documents: DocumentsTransaction, shelf: Shelf, *pages: PageText, **data: bool) -> bool:
    result = PreparedText(pages=pages, **data)
    with documents() as store:
        return store.preparations.replace(shelf.garage.id, shelf.document.id, result)


def read(documents: DocumentsTransaction, shelf: Shelf, page: PageText) -> bool:
    with documents() as store:
        return store.preparations.save_page(shelf.garage.id, shelf.document.id, page)


def next_unread(documents: DocumentsTransaction, shelf: Shelf) -> int | None:
    with documents() as store:
        return store.preparations.next_unread(shelf.garage.id, shelf.document.id)


def result_of(documents: DocumentsTransaction, shelf: Shelf) -> PreparationResult | None:
    with documents() as store:
        found = store.preparations.results(shelf.garage.id, [shelf.document.id])
    return found.get(shelf.document.id)


def chunks(saved: Saved, shelf: Shelf) -> list[tuple[object, ...]]:
    rows = [row for row in saved()["document_chunk"] if row.document_id == shelf.document.id]
    assert {row.workshop_id for row in rows} <= {shelf.garage.id}
    return sorted(tuple(getattr(row, name) for name in CHUNK) for row in rows)


# --- La primera vez


def test_each_page_is_kept_with_its_source(
    documents: DocumentsTransaction, north: Shelf, saved: Saved
) -> None:
    """AC-001, AC-002 y AC-003: DATA-R004."""
    assert prepare(documents, north, a_page(1, "Culata, 90 Nm"), a_page(2, "Bielas", OCR))

    assert chunks(saved, north) == [
        (1, "Culata, 90 Nm", "native", "pdftotext", "25.03", NOW),
        (2, "Bielas", "ocr", "tesseract", "5.5.0", NOW),
    ]
    assert result_of(documents, north) == PreparationResult(has_text=True)


@pytest.mark.parametrize("name", ["is_partial", "has_pdf"])
def test_result_comes_back_as_it_was_saved(
    documents: DocumentsTransaction, north: Shelf, name: str
) -> None:
    prepare(documents, north, **{name: True})

    assert result_of(documents, north) == PreparationResult(**{name: True})


def test_nothing_is_told_before_preparing_it(documents: DocumentsTransaction, north: Shelf) -> None:
    assert result_of(documents, north) is None
    assert next_unread(documents, north) is None


def test_preparing_again_replaces_everything(
    documents: DocumentsTransaction, north: Shelf, saved: Saved
) -> None:
    """AC-115."""
    prepare(documents, north, a_page(1, "viejo"), waiting(2), a_page(3, "viejo"), has_pdf=True)

    prepare(documents, north, a_page(1, "nuevo"), a_page(2, ""))
    once = (chunks(saved, north), result_of(documents, north))
    prepare(documents, north, a_page(1, "nuevo"), a_page(2, ""))

    assert [(position, text) for position, text, *_ in once[0]] == [(1, "nuevo"), (2, "")]
    assert once[1] == PreparationResult(has_text=True)
    assert (chunks(saved, north), result_of(documents, north)) == once


# --- El OCR, pagina a pagina


def test_scanned_pages_are_read_in_order(
    documents: DocumentsTransaction, north: Shelf, saved: Saved
) -> None:
    """AC-103: cada una se guarda al leerla, y la siguiente es la primera que falta."""
    prepare(documents, north, waiting(1), a_page(2, ""), waiting(3))
    assert next_unread(documents, north) == 1
    assert result_of(documents, north) == PreparationResult(has_unread_pages=True)

    assert read(documents, north, a_page(1, "Leida", OCR))

    assert next_unread(documents, north) == 3
    assert result_of(documents, north) == PreparationResult(has_text=True, has_unread_pages=True)
    assert chunks(saved, north)[0] == (1, "Leida", "ocr", "tesseract", "5.5.0", NOW)

    assert read(documents, north, a_page(3, "", OCR))

    assert next_unread(documents, north) is None
    assert result_of(documents, north) == PreparationResult(has_text=True)


def test_unreadable_page_does_not_stop_the_rest(
    documents: DocumentsTransaction, north: Shelf
) -> None:
    """AC-108. No se vuelve a intentar, y las siguientes no borran el aviso."""
    prepare(documents, north, waiting(1), waiting(2))

    read(documents, north, PageText(position=1, source=OCR, is_readable=False))
    assert next_unread(documents, north) == 2
    read(documents, north, a_page(2, "Bielas", OCR))

    assert result_of(documents, north) == PreparationResult(has_text=True, is_partial=True)


def test_each_document_has_its_own_result(
    documents: DocumentsTransaction, north: Shelf, south: Shelf
) -> None:
    """Leer una pagina de uno no cambia lo que se dice del otro."""
    prepare(documents, north, waiting(1), waiting(2))
    prepare(documents, south, a_page(1, ""))

    read(documents, north, a_page(1, "Bielas", OCR))
    read(documents, north, PageText(position=2, source=OCR, is_readable=False))
    prepare(documents, north, waiting(1))

    assert result_of(documents, south) == PreparationResult()
    assert result_of(documents, north) == PreparationResult(has_unread_pages=True)


# --- El documento


def test_worker_finds_the_document_of_any_workshop(
    documents: DocumentsTransaction, shelves: tuple[Shelf, Shelf]
) -> None:
    """La unica consulta sin taller: el worker lo toma del documento."""
    with documents() as store:
        found = [store.preparations.find(shelf.document.id) for shelf in shelves]
        assert store.preparations.find("no-existe") is None

    assert [each and each.workshop_id for each in found] == [each.garage.id for each in shelves]
    assert [each and each.id for each in found] == [each.document.id for each in shelves]


def test_text_disappears_with_its_document(
    documents: DocumentsTransaction, north: Shelf, south: Shelf, saved: Saved
) -> None:
    """AC-112, AC-113 y AC-114: el otro taller conserva el suyo."""
    for shelf in (north, south):
        prepare(documents, shelf, a_page(1, "Culata"), waiting(2))
    kept = chunks(saved, south)

    with documents() as store:
        store.documents.delete(north.garage.id, north.document.id)

    assert chunks(saved, north) == []
    assert [row.document_id for row in saved()["document_preparation"]] == [south.document.id]
    assert chunks(saved, south) == kept
    # El worker termina despues: su resultado se descarta sin error.
    before = saved()
    assert not prepare(documents, north, a_page(1, "Culata"))
    assert not read(documents, north, a_page(2, "Bielas", OCR))
    assert saved() == before


# --- Aislamiento (TEST-R010)


def test_workshops_do_not_reach_each_others_text(
    documents: DocumentsTransaction, north: Shelf, south: Shelf, saved: Saved
) -> None:
    """AC-212. Con el taller equivocado, como si no existiera."""
    prepare(documents, south, a_page(1, "De Sur"), waiting(2))
    crossed = Shelf(north.garage, south.document)
    before = saved()

    assert result_of(documents, crossed) is None
    assert next_unread(documents, crossed) is None
    assert not prepare(documents, crossed, a_page(1, "De Norte"))
    assert not read(documents, crossed, a_page(2, "De Norte", OCR))

    assert saved() == before


def test_shared_document_tells_everyone_how_it_is(
    documents: DocumentsTransaction, north: Shelf, south: Shelf
) -> None:
    """AC-116. Al retirarlo, los demas dejan de saberlo."""
    prepare(documents, south, a_page(1, "Culata"), has_pdf=True)
    seen_from_north = Shelf(north.garage, south.document)

    with documents() as store:
        private = store.documents.get(south.garage.id, south.document.id)
        assert private is not None
        store.documents.update(private.shared())
    while_shared = result_of(documents, seen_from_north)
    with documents() as store:
        store.documents.update(private)

    assert while_shared == PreparationResult(has_text=True, has_pdf=True)
    assert result_of(documents, seen_from_north) is None
    assert result_of(documents, south) == while_shared
