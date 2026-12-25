"""Aislamiento de documentos y anotaciones entre dos talleres (TEST-R010, ADR-0014)."""

from __future__ import annotations

from dataclasses import replace
from typing import NamedTuple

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
from sqlalchemy.exc import IntegrityError

from app.container import Container
from app.contexts.documents.domain.annotation import Annotation
from app.contexts.documents.domain.document import Document
from app.contexts.documents.ports.repositories import DocumentFilters, DocumentsTransaction
from app.contexts.vehicles.domain.vehicle_model import VehicleModel
from app.platform.db import unit_of_work
from app.shared.errors import NotFoundError
from app.shared.pagination import Page

pytestmark = pytest.mark.usefixtures("no_initial_models")


class Shelf(NamedTuple):
    """Lo que tiene un taller: uno de cada, y una anotacion en cada uno."""

    garage: Garage
    private: Document
    shared: Document
    trashed: Document
    notes: list[Annotation]


@pytest.fixture
def documents(container: Container) -> DocumentsTransaction:
    return container.documents_transaction


@pytest.fixture
def shelves(container: Container, documents: DocumentsTransaction) -> tuple[Shelf, Shelf]:
    model = add_model(container, "Inventado")
    north, south = (_fill(container, documents, name, model) for name in ("Norte", "Sur"))
    return north, south


def _fill(
    container: Container, documents: DocumentsTransaction, name: str, model: VehicleModel
) -> Shelf:
    garage = open_garage(container, name, model)
    with container.taxonomy_reading() as store:
        category = store.categories.list_page(Page(1)).items[0].id
    private, shared, trashed = (
        a_document(
            garage,
            category,
            f"{kind} {name}",
            title=f"{kind} {name}",
            model_ids=[model.id],
            vehicle_ids=[garage.red],
        )
        for kind in ("privado", "compartido", "borrado")
    )
    shared, trashed = shared.shared(), trashed.changed({"is_trashed": True})
    save(documents, private, shared, trashed)
    notes = [
        Annotation.create(garage.id, document.id, garage.account_id, NOW, text=f"Nota de {name}")
        for document in (private, shared, trashed)
    ]
    with documents() as store:
        for note in notes:
            store.annotations.add(note)
    return Shelf(garage, private, shared, trashed, notes)


def test_each_workshop_reads_its_own_and_what_is_shared(
    documents: DocumentsTransaction, shelves: tuple[Shelf, Shelf]
) -> None:
    """AC-008 y AC-202 (WKS-R006)."""
    for own, foreign in (shelves, shelves[::-1]):
        workshop_id = own.garage.id
        with documents() as store:
            for document in (own.private, own.shared, own.trashed):
                assert store.documents.get(workshop_id, document.id) == document
            for document in (foreign.private, foreign.trashed):
                assert store.documents.get(workshop_id, document.id) is None
                same = store.documents.find_same_file(workshop_id, document.file.content_hash)
                assert same is None
        assert sorted(titles(documents, own.garage)) == sorted(
            [own.private.title, own.shared.title, foreign.shared.title]
        )
        assert titles(documents, own.garage, TRASH) == [own.trashed.title]


def test_counts_only_what_each_workshop_sees(
    documents: DocumentsTransaction, shelves: tuple[Shelf, Shelf]
) -> None:
    """AC-218: ni el privado ni el de la papelera de otro taller suman (WKS-R006)."""
    category = shelves[0].private.category_id
    seen = {
        ALL: 3,
        TRASH: 1,
        DocumentFilters(only_own=True): 2,
        DocumentFilters(only_shared=True): 2,
        DocumentFilters(only_own=True, only_shared=True): 1,
    }
    with documents() as store:
        for shelf in shelves:
            for filters, total in seen.items():
                counts = store.documents.count_by_category(shelf.garage.id, filters)
                assert counts == {category: total}


def test_shared_document_does_not_say_whose_cars_use_it(
    documents: DocumentsTransaction, shelves: tuple[Shelf, Shelf]
) -> None:
    """AC-008: cada taller ve solo sus propios vinculos."""
    (north, *_), (south, _, shared, *_) = shelves
    seen = replace(shared, vehicle_ids=())
    of_a_foreign_car = DocumentFilters(vehicle_id=south.red)

    with documents() as store:
        assert store.documents.get(north.id, shared.id) == seen
        assert store.documents.find_same_file(north.id, shared.file.content_hash) == seen
        assert seen in store.documents.list_page(north.id, ALL, Page()).items
        assert store.documents.list_page(north.id, of_a_foreign_car, Page()).items == []

        store.documents.link_vehicle(north.id, shared.id, north.blue)
        mine = store.documents.get(north.id, shared.id)
        assert mine == replace(shared, vehicle_ids=(north.blue,))
        assert store.documents.get(south.id, shared.id) == shared


def test_own_copy_is_found_before_the_shared_one(
    documents: DocumentsTransaction, shelves: tuple[Shelf, Shelf]
) -> None:
    """AC-101: si el fichero es propio, se dice cual es el propio."""
    north, south = shelves
    twin = replace(a_document(north.garage, north.private.category_id), file=south.shared.file)
    save(documents, twin)

    with documents() as store:
        for owner, expected in ((north, twin), (south, south.shared)):
            found = store.documents.find_same_file(owner.garage.id, twin.file.content_hash)
            assert found == expected


def test_retired_document_comes_back_with_what_others_wrote(
    documents: DocumentsTransaction, shelves: tuple[Shelf, Shelf]
) -> None:
    """AC-009 (DOC-R010)."""
    north, shared = shelves[0].garage, shelves[1].shared
    note = Annotation.create(north.id, shared.id, north.account_id, NOW, text="Del Norte")
    with documents() as store:
        store.documents.link_vehicle(north.id, shared.id, north.red)
        store.annotations.add(note)

        store.documents.update(shared.unshared())
        assert store.documents.get(north.id, shared.id) is None
        of_my_car = store.documents.list_page(
            north.id, DocumentFilters(vehicle_id=north.red), Page()
        )
        assert shared.id not in {document.id for document in of_my_car.items}

        store.documents.update(shared)
        again = store.documents.get(north.id, shared.id)
        assert again == replace(shared, vehicle_ids=(north.red,))
        assert store.annotations.list_page(north.id, shared.id, Page()).items == [note]


def test_document_of_another_workshop_cannot_be_changed_or_deleted(
    documents: DocumentsTransaction, shelves: tuple[Shelf, Shelf], saved: Saved
) -> None:
    """AC-202 y AC-204: tampoco el compartido, ni se puede traer al taller propio."""
    before = saved()
    (north, *_), south = shelves

    for document in (south.private, south.shared, south.trashed):
        with pytest.raises(NotFoundError, match="el documento"), documents() as store:
            store.documents.update(replace(document, workshop_id=north.id, title="Mio"))
        with pytest.raises(NotFoundError, match="el documento"), documents() as store:
            store.documents.delete(north.id, document.id)

    assert saved() == before


def test_cars_of_another_workshop_are_out_of_reach(
    documents: DocumentsTransaction, shelves: tuple[Shelf, Shelf], saved: Saved
) -> None:
    """AC-205."""
    before = saved()
    north, south = shelves
    foreign_car = south.garage.red

    with pytest.raises(NotFoundError, match="el coche"), documents() as store:
        store.documents.link_vehicle(north.garage.id, north.private.id, foreign_car)
    with documents() as store:
        store.documents.unlink_vehicle(north.garage.id, south.shared.id, foreign_car)

    assert saved() == before


def test_database_rejects_a_car_of_another_workshop(
    container: Container, shelves: tuple[Shelf, Shelf], saved: Saved
) -> None:
    """AC-205: aunque se escriba por otra via."""
    before = saved()
    north, south = shelves
    link = {"document": north.private.id, "car": south.garage.red, "workshop": north.garage.id}

    with (
        pytest.raises(IntegrityError, match="FOREIGN KEY"),
        unit_of_work(container.session_factory) as session,
    ):
        session.execute(
            sa.text("INSERT INTO document_vehicle VALUES (:document, :car, :workshop)"), link
        )

    assert saved() == before


def test_annotations_never_leave_the_workshop(
    documents: DocumentsTransaction, shelves: tuple[Shelf, Shelf], saved: Saved
) -> None:
    """AC-015 y AC-202 (DOC-R006): tampoco las de un documento compartido."""
    before = saved()
    (north, *_), south = shelves

    for note in south.notes:
        with documents() as store:
            assert store.annotations.get(north.id, note.id) is None
            assert store.annotations.list_page(north.id, note.document_id, Page()).total == 0
            own = store.annotations.list_page(south.garage.id, note.document_id, Page())
            assert own.items == [note]
        with pytest.raises(NotFoundError, match="la anotación"), documents() as store:
            store.annotations.update(replace(note, workshop_id=north.id, text="Mia"))
        with pytest.raises(NotFoundError, match="la anotación"), documents() as store:
            store.annotations.delete(north.id, note.id)

    assert saved() == before


def test_releasing_a_car_of_another_workshop_does_nothing(
    container: Container, shelves: tuple[Shelf, Shelf], saved: Saved
) -> None:
    before = saved()
    north, south = shelves

    with container.vehicles_transaction() as store:
        store.documents.release_unit(north.garage.id, south.garage.red)

    assert saved() == before


def test_links_of_others_do_not_count_when_a_car_is_deleted(
    container: Container, documents: DocumentsTransaction, shelves: tuple[Shelf, Shelf]
) -> None:
    """DOC-R013: de lo que dejo de compartirse no se nota que otro taller lo usaba (WKS-R004)."""
    north, south = shelves[0].garage, shelves[1].garage
    category = shelves[1].private.category_id
    of_red, of_blue = (
        a_document(south, category, content, vehicle_ids=[south.red]) for content in ("uno", "dos")
    )
    save(documents, of_red, of_blue)
    with documents() as store:
        for document, car in ((of_red, north.red), (of_blue, north.blue)):
            store.documents.update(document.shared())
            store.documents.link_vehicle(north.id, document.id, car)
            store.documents.update(document)

    # Que otro taller elimine su coche no manda a la papelera lo que no es suyo.
    with container.vehicles_transaction() as vehicles:
        vehicles.documents.release_unit(north.id, north.red)
    with documents() as store:
        assert store.documents.get(south.id, of_red.id) == of_red

    with container.vehicles_transaction() as vehicles:
        vehicles.documents.release_unit(south.id, south.red)
    with documents() as store:
        for document in (of_red, of_blue):
            trashed = replace(document, vehicle_ids=(), is_trashed=True)
            assert store.documents.get(south.id, document.id) == trashed
        # Si se vuelve a compartir, el otro taller recupera su vinculo (DOC-R010).
        store.documents.update(of_blue.shared())
        again = store.documents.get(north.id, of_blue.id)
        assert again is not None and again.vehicle_ids == (north.blue,)
