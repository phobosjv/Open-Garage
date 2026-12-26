"""Que pasa con los documentos al borrar un modelo o un coche (VEH-R007, DOC-R013)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace

import pytest
from documents_support import (
    NOW,
    Garage,
    Saved,
    a_document,
    add_model,
    open_garage,
    save,
)
from fastapi.testclient import TestClient

from app.container import Container
from app.contexts.documents.domain.annotation import Annotation
from app.contexts.documents.domain.document import Brand, Document
from app.contexts.identity.domain.account import Account
from app.contexts.vehicles.domain.vehicle_model import VehicleModel
from app.platform.audit import SqlAuditLog
from app.shared.pagination import Page
from app.shared.principal import Principal, Role

pytestmark = pytest.mark.usefixtures("no_initial_models")

ADMIN = Principal("ana", "otro", Role.ADMIN)
MODELS = "/api/v1/vehicle-models"


@pytest.fixture
def admin(signed_in: Callable[..., TestClient], ana: Account) -> TestClient:
    return signed_in(ana.username)


@pytest.fixture
def common(app_container: Container) -> VehicleModel:
    """El de los coches de los dos talleres."""
    return add_model(app_container, "Inventado")


@pytest.fixture
def east(app_container: Container, common: VehicleModel) -> Garage:
    return open_garage(app_container, "Este", common)


@pytest.fixture
def south(app_container: Container, common: VehicleModel) -> Garage:
    return open_garage(app_container, "Sur", common)


@pytest.fixture
def category(app_container: Container) -> str:
    with app_container.taxonomy_reading() as store:
        return store.categories.list_page(Page(1)).items[0].id


def _read(container: Container, workshop_id: str, documents: Sequence[Document]) -> list[object]:
    with container.documents_reading() as store:
        return [store.documents.get(workshop_id, document.id) for document in documents]


def _owner(garage: Garage) -> Principal:
    return Principal(garage.account_id, garage.id, Role.OWNER)


def _delete_car(container: Container, garage: Garage, car: str) -> None:
    """Dos pasos: archivarlo y eliminarlo (VEH-R008)."""
    owner = _owner(garage)
    container.vehicle_units.change(owner, car, {"is_archived": True})
    container.vehicle_units.delete(owner, car)


# --- Borrar un modelo


def test_documents_of_every_workshop_go_to_the_other_model(
    app_container: Container, admin: TestClient, east: Garage, south: Garage, category: str
) -> None:
    """AC-013. El segundo ya estaba en los dos modelos: queda vinculado una sola vez."""
    wrong, right, third = (add_model(app_container, name).id for name in ("Mal", "Bien", "Otro"))
    private = a_document(east, category, "uno", model_ids=[wrong], vehicle_ids=[east.red])
    shared = a_document(east, category, "dos", model_ids=[wrong, right]).shared()
    trashed = a_document(south, category, "tres", model_ids=[wrong, third])
    trashed = trashed.changed({"is_trashed": True})
    unrelated = a_document(south, category, "cuatro", model_ids=[third])
    save(app_container.documents_transaction, private, shared, trashed, unrelated)

    deleted = admin.delete(f"{MODELS}/{wrong}", params={"replacement_id": right})

    assert (deleted.status_code, deleted.content) == (204, b"")
    assert _read(app_container, east.id, [private, shared]) == [
        replace(private, model_ids=(right,)),
        replace(shared, model_ids=(right,)),
    ]
    assert _read(app_container, south.id, [trashed, unrelated]) == [
        replace(trashed, model_ids=tuple(sorted([right, third]))),
        unrelated,
    ]


def test_model_with_documents_needs_a_replacement(
    app_container: Container, admin: TestClient, south: Garage, category: str, saved: Saved
) -> None:
    """AC-214: aunque el unico sea privado de otro taller. No dice cuantos ni de quien."""
    model = add_model(app_container, "Sin coches").id
    save(app_container.documents_transaction, a_document(south, category, model_ids=[model]))
    before = saved()

    refused = admin.delete(f"{MODELS}/{model}")

    assert refused.status_code == 409
    assert refused.json()["error"] == {
        "code": "conflict",
        "message": "Hay documentos de este modelo. Elige otro para ellos antes de borrarlo",
        "details": {"fields": ["query.replacement_id"]},
    }
    assert saved() == before


def test_cars_and_documents_go_together_to_the_other_model(
    app_container: Container, admin: TestClient, east: Garage, common: VehicleModel, category: str
) -> None:
    """Si hay de los dos se avisa de los coches, y elegir otro modelo vale para ambos."""
    right = add_model(app_container, "Bien").id
    document = a_document(east, category, model_ids=[common.id])
    save(app_container.documents_transaction, document)

    refused = admin.delete(f"{MODELS}/{common.id}")
    assert (refused.status_code, "Hay coches" in refused.text) == (409, True)

    deleted = admin.delete(f"{MODELS}/{common.id}", params={"replacement_id": right})
    assert deleted.status_code == 204
    assert _read(app_container, east.id, [document]) == [replace(document, model_ids=(right,))]
    assert app_container.vehicle_units.get(_owner(east), east.red).model.id == right


# --- Eliminar un coche


def test_documents_only_of_a_deleted_car_go_to_the_trash(
    app_container: Container, east: Garage, south: Garage, common: VehicleModel, category: str
) -> None:
    """AC-014."""
    only = a_document(east, category, "solo suyo", vehicle_ids=[east.red])
    of_two = a_document(east, category, "de dos coches", vehicle_ids=[east.red, east.blue])
    of_model = a_document(
        east, category, "del modelo", vehicle_ids=[east.red], model_ids=[common.id]
    )
    shared = a_document(east, category, "compartido", vehicle_ids=[east.red]).shared()
    foreign = a_document(south, category, "de otro taller").shared()
    documents = [only, of_two, of_model, shared, foreign]
    save(app_container.documents_transaction, *documents)
    note = Annotation.create(east.id, only.id, east.account_id, NOW, text="Nota")
    with app_container.documents_transaction() as store:
        store.documents.link_vehicle(east.id, foreign.id, east.red)
        store.annotations.add(note)

    _delete_car(app_container, east, east.red)

    trashed = replace(only, vehicle_ids=(), is_trashed=True)
    assert _read(app_container, east.id, documents) == [
        trashed,
        replace(of_two, vehicle_ids=(east.blue,)),
        replace(of_model, vehicle_ids=()),
        replace(shared, vehicle_ids=()),
        foreign,
    ]
    with app_container.documents_transaction() as store:
        assert store.annotations.list_page(east.id, only.id, Page()).items == [note]
        recovered = trashed.changed({"is_trashed": False})
        store.documents.update(recovered)
        assert store.documents.get(east.id, only.id) == replace(only, vehicle_ids=())


def test_general_documents_and_those_of_a_brand_are_not_only_of_the_car(
    app_container: Container, east: Garage, category: str
) -> None:
    """AC-014: sirven tambien para otros coches, y no van a la papelera (DOC-R013)."""
    general = a_document(east, category, "general", is_general=True, vehicle_ids=[east.red])
    of_brand = a_document(
        east, category, "de la marca", brands=[Brand("SEAT", "seat")], vehicle_ids=[east.red]
    )
    save(app_container.documents_transaction, general, of_brand)

    _delete_car(app_container, east, east.red)

    assert _read(app_container, east.id, [general, of_brand]) == [
        replace(general, vehicle_ids=()),
        replace(of_brand, vehicle_ids=()),
    ]


def test_documents_without_that_car_are_left_alone(
    app_container: Container, east: Garage, category: str
) -> None:
    """Los generales, sin coche ni modelo, no sobran (DOC-R002). Lo ya borrado sigue borrado."""
    general = a_document(east, category, "general")
    of_blue = a_document(east, category, "del azul", vehicle_ids=[east.blue])
    trashed = a_document(east, category, "borrado", vehicle_ids=[east.red])
    trashed = trashed.changed({"is_trashed": True})
    save(app_container.documents_transaction, general, of_blue, trashed)

    _delete_car(app_container, east, east.red)

    assert _read(app_container, east.id, [general, of_blue, trashed]) == [
        general,
        of_blue,
        replace(trashed, vehicle_ids=()),
    ]


# --- Todo o nada


@pytest.mark.parametrize("deleted", ["model", "car"])
def test_documents_stay_if_it_cannot_be_recorded(
    app_container: Container,
    east: Garage,
    category: str,
    saved: Saved,
    monkeypatch: pytest.MonkeyPatch,
    deleted: str,
) -> None:
    """AC-215."""

    def fail(*_: object) -> None:
        raise RuntimeError("fallo simulado")

    wrong, right = (add_model(app_container, name).id for name in ("Mal", "Bien"))
    save(
        app_container.documents_transaction,
        a_document(east, category, "uno", model_ids=[wrong]),
        a_document(east, category, "dos", vehicle_ids=[east.red]),
    )
    app_container.vehicle_units.change(_owner(east), east.red, {"is_archived": True})
    before = saved()
    monkeypatch.setattr(SqlAuditLog, "record", fail)

    with pytest.raises(RuntimeError):
        if deleted == "model":
            app_container.vehicle_models.delete(ADMIN, wrong, right)
        else:
            app_container.vehicle_units.delete(_owner(east), east.red)

    assert saved() == before
