"""Repositorio de documentos con SQLite real (TEST-R004)."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import pytest
import sqlalchemy as sa
from documents_support import (
    ALL,
    NOW,
    TRASH,
    Garage,
    Saved,
    a_document,
    add_model,
    open_garage,
    save,
    titles,
)

from app.container import Container
from app.contexts.documents.domain.annotation import Annotation
from app.contexts.documents.domain.document import DocumentKind
from app.contexts.documents.domain.settings import DocumentSettings
from app.contexts.documents.ports.repositories import DocumentFilters, DocumentsTransaction
from app.shared.audit import AuditEntry
from app.shared.errors import ConflictError, NotFoundError, ValidationError
from app.shared.pagination import Page

pytestmark = pytest.mark.usefixtures("no_initial_models")


@pytest.fixture
def documents(container: Container) -> DocumentsTransaction:
    return container.documents_transaction


@pytest.fixture
def models(container: Container) -> list[str]:
    return [add_model(container, name).id for name in ("Inventado uno", "Inventado dos")]


@pytest.fixture
def north(container: Container) -> Garage:
    return open_garage(container, "Norte", add_model(container, "Norte"))


@pytest.fixture
def south(container: Container) -> Garage:
    return open_garage(container, "Sur", add_model(container, "Sur"))


@pytest.fixture
def categories(container: Container) -> list[str]:
    with container.taxonomy_reading() as store:
        return [category.id for category in store.categories.list_page(Page(3)).items]


def test_document_is_read_as_it_was_saved(
    documents: DocumentsTransaction, north: Garage, categories: list[str], models: list[str]
) -> None:
    """AC-001 y AC-002."""
    minimum = a_document(north, categories[0], "frenos")
    complete = a_document(
        north,
        categories[1],
        "motor",
        kind=DocumentKind.DIAGRAM,
        description="Uno\n\ndos",
        model_ids=models,
        vehicle_ids=[north.red, north.blue],
    )
    save(documents, minimum, complete)

    with documents() as store:
        assert store.documents.get(north.id, minimum.id) == minimum
        assert store.documents.get(north.id, complete.id) == complete
        assert store.documents.get(north.id, "no-existe") is None


def test_most_recent_documents_go_first(
    documents: DocumentsTransaction, north: Garage, categories: list[str]
) -> None:
    """AC-001."""
    old, middle, new = (
        replace(a_document(north, categories[0], name), created_at=NOW + timedelta(days=day))
        for day, name in enumerate(["uno", "dos", "tres"])
    )
    save(documents, middle, new, old)

    assert titles(documents, north) == ["Manual de tres", "Manual de dos", "Manual de uno"]


def test_documents_uploaded_at_once_are_listed_in_pages(
    documents: DocumentsTransaction, north: Garage, categories: list[str]
) -> None:
    """AC-109."""
    uploaded = [a_document(north, categories[0], str(number)) for number in range(5)]
    save(documents, *uploaded)

    with documents() as store:
        pages = [store.documents.list_page(north.id, ALL, Page(2, at)) for at in (0, 2, 4)]

    assert {page.total for page in pages} == {5}
    listed = [document.id for page in pages for document in page.items]
    assert sorted(listed) == sorted(document.id for document in uploaded)


def test_filters_can_be_combined(
    documents: DocumentsTransaction,
    north: Garage,
    south: Garage,
    categories: list[str],
    models: list[str],
) -> None:
    """AC-107 y AC-108."""
    engine, gearbox, brakes = categories
    save(
        documents,
        a_document(north, engine, "motor", model_ids=[models[0]], vehicle_ids=[north.red]),
        a_document(north, gearbox, "caja", kind=DocumentKind.PHOTO, model_ids=models),
        a_document(north, brakes, "frenos").shared(),
        a_document(north, engine, "viejo").changed({"is_trashed": True}),
        a_document(south, brakes, "ajeno", vehicle_ids=[south.red], model_ids=models).shared(),
    )

    def found(**filters: object) -> set[str]:
        chosen = DocumentFilters(**filters)  # type: ignore[arg-type]
        return {title.removeprefix("Manual de ") for title in titles(documents, north, chosen)}

    assert found() == {"motor", "caja", "frenos", "ajeno"}
    assert found(category_ids=[engine, gearbox]) == {"motor", "caja"}
    assert found(category_ids=[]) == set()
    assert found(kind=DocumentKind.PHOTO) == {"caja"}
    assert found(model_id=models[0]) == {"motor", "caja", "ajeno"}
    assert found(model_id="no-existe") == set()
    assert found(vehicle_id=north.red) == {"motor"}
    assert found(vehicle_id=north.blue) == set()
    assert found(only_own=True) == {"motor", "caja", "frenos"}
    assert found(only_shared=True) == {"frenos", "ajeno"}
    assert found(only_own=True, only_shared=True) == {"frenos"}
    assert found(is_trashed=True) == {"viejo"}
    assert found(model_id=models[1], kind=DocumentKind.MANUAL) == {"ajeno"}


def test_document_can_be_changed(
    documents: DocumentsTransaction, north: Garage, categories: list[str], models: list[str]
) -> None:
    """AC-006 y AC-010: cambia todo menos el fichero, los coches y la fecha."""
    before = a_document(
        north, categories[0], description="Uno", model_ids=models[:1], vehicle_ids=[north.red]
    )
    unrelated = a_document(north, categories[0], "motor", model_ids=models)
    save(documents, before, unrelated)
    changed = before.changed(
        {
            "title": "Frenos",
            "kind": DocumentKind.GUIDE,
            "category_id": categories[1],
            "description": None,
            "model_ids": models[1:],
            "is_trashed": True,
        }
    )

    with documents() as store:
        store.documents.update(changed)

        assert store.documents.get(north.id, before.id) == changed
        assert store.documents.get(north.id, unrelated.id) == unrelated


def test_vehicles_are_linked_one_by_one(
    documents: DocumentsTransaction, north: Garage, categories: list[str]
) -> None:
    """AC-007 y AC-110."""
    document = a_document(north, categories[0], vehicle_ids=[north.red])
    save(documents, document)

    with documents() as store:
        for _ in range(2):
            store.documents.link_vehicle(north.id, document.id, north.blue)
        both = replace(document, vehicle_ids=tuple(sorted([north.red, north.blue])))
        assert store.documents.get(north.id, document.id) == both

        for _ in range(2):
            store.documents.unlink_vehicle(north.id, document.id, north.blue)
        assert store.documents.get(north.id, document.id) == document


def test_what_does_not_exist_cannot_be_chosen(
    documents: DocumentsTransaction, north: Garage, categories: list[str], saved: Saved
) -> None:
    """AC-205 y AC-207: y no queda nada a medias."""
    document = a_document(north, categories[0])
    save(documents, document)
    before = saved()

    for wrong, message in (
        ({"category_id": "no-existe"}, "La categoría elegida no existe"),
        ({"model_ids": ["no-existe"]}, "El modelo elegido no existe"),
        ({"vehicle_ids": ["no-existe"]}, "El coche elegido no existe"),
    ):
        data = {"category_id": categories[0], **wrong}
        with pytest.raises(ValidationError, match=message):
            save(documents, a_document(north, content="motor", **data))  # type: ignore[arg-type]
        if "vehicle_ids" not in wrong:
            with pytest.raises(ValidationError, match=message), documents() as store:
                store.documents.update(replace(document, **wrong))  # type: ignore[arg-type]
    with pytest.raises(NotFoundError, match="No se encontró el coche"), documents() as store:
        store.documents.link_vehicle(north.id, document.id, "no-existe")

    assert saved() == before


def test_workshop_does_not_repeat_a_file(
    documents: DocumentsTransaction, north: Garage, categories: list[str], saved: Saved
) -> None:
    """AC-101 y AC-105: lo decide la base de datos, tambien en la papelera."""
    original = a_document(north, categories[0]).changed({"is_trashed": True})
    save(documents, original)
    before = saved()

    with pytest.raises(ConflictError, match="Ya tienes ese documento"):
        save(documents, a_document(north, categories[1], title="Otro"))

    assert saved() == before
    with documents() as store:
        assert store.documents.find_same_file(north.id, original.file.content_hash) == original
        assert store.documents.find_same_file(north.id, "0" * 64) is None


def test_same_file_is_kept_once(
    documents: DocumentsTransaction, north: Garage, south: Garage, categories: list[str]
) -> None:
    """AC-103 (DOC-R008): el que sobra es el recien subido."""
    first, second = (a_document(garage, categories[0]) for garage in (north, south))
    with documents() as store:
        assert store.documents.add(first) == first
        kept = store.documents.add(second)
    assert kept == replace(second, file=first.file)

    trashed = [document.changed({"is_trashed": True}) for document in (first, kept)]
    with documents() as store:
        for document in trashed:
            store.documents.update(document)
        assert store.documents.delete(north.id, first.id) is None
        assert store.documents.get(south.id, second.id) == trashed[1]
        assert store.documents.delete(south.id, second.id) == first.file


def test_file_can_be_uploaded_again_after_being_deleted(
    documents: DocumentsTransaction, north: Garage, categories: list[str], saved: Saved
) -> None:
    """AC-011 y AC-106: el nuevo no hereda el fichero que se va a borrar."""
    old, new = a_document(north, categories[0]), a_document(north, categories[0])
    save(documents, old)

    with documents() as store:
        assert store.documents.delete(north.id, old.id) == old.file
        assert store.documents.add(new) == new

    assert [row.id for row in saved()["stored_file"]] == [new.file.id]


def test_only_one_document_shares_each_file(
    documents: DocumentsTransaction, north: Garage, south: Garage, categories: list[str]
) -> None:
    """AC-104."""
    first, second = (a_document(garage, categories[0]) for garage in (north, south))
    save(documents, first.shared(), second)

    with (
        pytest.raises(ConflictError, match="Ese documento ya está compartido"),
        documents() as store,
    ):
        store.documents.update(replace(second, file=first.file).shared())
    with documents() as store:
        store.documents.update(first.unshared())
        store.documents.update(replace(second, file=first.file).shared())

    assert titles(documents, north, DocumentFilters(only_shared=True)) == [second.title]


def test_deleted_document_takes_everything_with_it(
    documents: DocumentsTransaction,
    north: Garage,
    south: Garage,
    categories: list[str],
    models: list[str],
    saved: Saved,
) -> None:
    """AC-011: tambien lo que escribio y vinculo otro taller (DOC-R012)."""
    document = a_document(north, categories[0], model_ids=models, vehicle_ids=[north.red])
    unrelated = a_document(north, categories[0], "motor", model_ids=models)
    save(documents, document, unrelated)
    with documents() as store:
        store.documents.link_vehicle(south.id, document.id, south.red)
        for garage in (north, south):
            note = Annotation.create(garage.id, document.id, garage.account_id, NOW, text="Nota")
            store.annotations.add(note)

        store.documents.delete(north.id, document.id)

    left = saved()
    assert [row.id for row in left["document"]] == [unrelated.id]
    assert {row.document_id for row in left["document_model"]} == {unrelated.id}
    assert (left["document_vehicle"], left["annotation"]) == ([], [])


def test_unknown_document_cannot_be_changed_or_deleted(
    documents: DocumentsTransaction, north: Garage, categories: list[str]
) -> None:
    unknown = a_document(north, categories[0])

    with pytest.raises(NotFoundError, match="No se encontró el documento"), documents() as store:
        store.documents.update(unknown)
    with pytest.raises(NotFoundError, match="No se encontró el documento"), documents() as store:
        store.documents.delete(north.id, unknown.id)


def test_document_and_its_record_go_together(
    documents: DocumentsTransaction, north: Garage, categories: list[str], saved: Saved
) -> None:
    """AC-214."""
    document = a_document(north, categories[0], vehicle_ids=[north.red])
    save(documents, document)
    before = saved()

    with pytest.raises(RuntimeError), documents() as store:
        store.documents.delete(north.id, document.id)
        store.audit.record(AuditEntry("document.deleted", document.id, "lola", north.id, NOW))
        raise RuntimeError("fallo simulado")

    assert saved() == before


def test_listing_does_not_ask_document_by_document(
    container: Container, documents: DocumentsTransaction, north: Garage, categories: list[str]
) -> None:
    """Con cien documentos en pantalla se notaria. Una consulta por cada tipo de vinculo."""
    save(documents, *(a_document(north, categories[0], str(number)) for number in range(20)))
    asked: list[str] = []
    listener = lambda *args: asked.append(args[2])  # noqa: E731
    sa.event.listen(container.engine, "before_cursor_execute", listener)

    assert len(titles(container.documents_reading, north)) == 20
    assert len([query for query in asked if query.startswith("SELECT")]) == 6


def test_upload_limit_is_kept(documents: DocumentsTransaction, saved: Saved) -> None:
    """AC-016 y AC-118."""
    with documents() as store:
        assert store.settings.get() is None
        for megabytes in (50, 1_024):
            store.settings.save(DocumentSettings(megabytes))
            assert store.settings.get() == DocumentSettings(megabytes)

    assert len(saved()["document_settings"]) == 1


def test_trash_is_only_seen_when_asked_for(
    documents: DocumentsTransaction, north: Garage, categories: list[str]
) -> None:
    """AC-010."""
    save(documents, a_document(north, categories[0]).changed({"is_trashed": True}))

    assert (titles(documents, north), titles(documents, north, TRASH)) == (
        [],
        ["Manual de frenos"],
    )
