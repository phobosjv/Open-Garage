"""Borrar una categoria con documentos: pasan a otra, sean de quien sean (TAX-R002)."""

from __future__ import annotations

from collections.abc import Callable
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
from app.contexts.documents.domain.document import Document
from app.contexts.identity.domain.account import Account
from app.platform.audit import SqlAuditLog
from app.shared.principal import Principal, Role

pytestmark = pytest.mark.usefixtures("no_initial_models")

ADMIN = Principal("ana", "otro", Role.ADMIN)
CATEGORIES = "/api/v1/categories"
REPLACEMENT = "replacement_id"


@pytest.fixture
def admin(signed_in: Callable[..., TestClient], ana: Account) -> TestClient:
    return signed_in(ana.username)


@pytest.fixture
def garages(app_container: Container) -> tuple[Garage, Garage]:
    model = add_model(app_container, "Inventado")
    east, south = (open_garage(app_container, name, model) for name in ("Este", "Sur"))
    return east, south


@pytest.fixture
def ids(app_container: Container) -> dict[str, str]:
    with app_container.taxonomy_reading() as store:
        return {category.name: category.id for category in store.categories.list_all()}


def _read(container: Container, document: Document) -> Document | None:
    with container.documents_reading() as store:
        return store.documents.get(document.workshop_id, document.id)


def test_documents_of_every_workshop_go_to_the_other_category(
    app_container: Container,
    admin: TestClient,
    garages: tuple[Garage, Garage],
    ids: dict[str, str],
    saved: Saved,
) -> None:
    """AC-111: privados, compartidos y en la papelera. No cambia nada mas."""
    east, south = garages
    used, other = ids["Embrague"], ids["Horquilla"]
    private = a_document(east, used, "uno", vehicle_ids=[east.red])
    shared = a_document(south, used, "dos").shared()
    trashed = a_document(south, used, "tres").changed({"is_trashed": True})
    unrelated = a_document(south, ids["Dirección"], "cuatro")
    save(app_container.documents_transaction, private, shared, trashed, unrelated)
    note = Annotation.create(east.id, private.id, east.account_id, NOW, text="Nota")
    with app_container.documents_transaction() as store:
        store.annotations.add(note)
    before = saved()

    deleted = admin.delete(f"{CATEGORIES}/{used}", params={REPLACEMENT: other})

    assert (deleted.status_code, deleted.content) == (204, b"")
    for document in (private, shared, trashed):
        assert _read(app_container, document) == replace(document, category_id=other)
    assert _read(app_container, unrelated) == unrelated
    after = saved()
    changed = {table for table, rows in after.items() if rows != before[table]}
    assert changed == {"category", "document", "audit_log"}
    [recorded] = set(after["audit_log"]) - set(before["audit_log"])
    assert (recorded.action, recorded.target_id) == ("category.deleted", used)
    assert recorded.workshop_id is None


def test_category_with_documents_needs_a_replacement(
    app_container: Container,
    admin: TestClient,
    garages: tuple[Garage, Garage],
    ids: dict[str, str],
    saved: Saved,
) -> None:
    """AC-209: aunque el unico este en la papelera de otro taller. No dice cuantos ni de quien."""
    used = ids["Embrague"]
    trashed = a_document(garages[1], used).changed({"is_trashed": True})
    save(app_container.documents_transaction, trashed)
    before = saved()

    refused = admin.delete(f"{CATEGORIES}/{used}")

    assert refused.status_code == 409
    assert refused.json()["error"] == {
        "code": "conflict",
        "message": "Hay documentos en esta categoría. Elige otra para ellos antes de borrarla",
        "details": {"fields": ["query.replacement_id"]},
    }
    for wrong, message in (
        (used, "Elige una categoría distinta de la que vas a borrar"),
        ("no-existe", "La categoría elegida no existe"),
    ):
        refused = admin.delete(f"{CATEGORIES}/{used}", params={REPLACEMENT: wrong})
        assert refused.status_code == 422
        assert refused.json()["error"] == {
            "code": "validation_error",
            "message": message,
            "details": {"fields": ["query.replacement_id"]},
        }
    assert saved() == before


@pytest.mark.parametrize("name", ["Frenos", "Climatización"])
def test_replacement_does_not_allow_deleting_a_fixed_category(
    app_container: Container,
    admin: TestClient,
    garages: tuple[Garage, Garage],
    ids: dict[str, str],
    saved: Saved,
    name: str,
) -> None:
    """TAX-R001 y TAX-R007: los documentos se quedan donde estaban."""
    save(app_container.documents_transaction, a_document(garages[0], ids[name]))
    before = saved()

    params = {REPLACEMENT: ids["Embrague"]}
    refused = admin.delete(f"{CATEGORIES}/{ids[name]}", params=params)

    assert refused.status_code == 409
    assert saved() == before


def test_empty_category_gives_the_same_answer(admin: TestClient, ids: dict[str, str]) -> None:
    """AC-111: por la respuesta no se sabe si habia documentos."""
    params = {REPLACEMENT: ids["Horquilla"]}

    deleted = admin.delete(f"{CATEGORIES}/{ids['Embrague']}", params=params)

    assert (deleted.status_code, deleted.content) == (204, b"")


def test_documents_stay_if_it_cannot_be_recorded(
    app_container: Container,
    garages: tuple[Garage, Garage],
    ids: dict[str, str],
    saved: Saved,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AC-209."""

    def fail(*_: object) -> None:
        raise RuntimeError("fallo simulado")

    save(app_container.documents_transaction, a_document(garages[0], ids["Embrague"]))
    before = saved()
    monkeypatch.setattr(SqlAuditLog, "record", fail)

    with pytest.raises(RuntimeError):
        app_container.categories.delete(ADMIN, ids["Embrague"], ids["Horquilla"])

    assert saved() == before
