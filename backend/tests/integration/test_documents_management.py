"""Documentos sin pasar por HTTP: permisos, anotaciones, fallos y dos cosas a la vez."""

from __future__ import annotations

import io
from collections.abc import Callable

import pytest
import sqlalchemy as sa
from documents_support import (
    ALL,
    Garage,
    Saved,
    a_pdf,
    add_model,
    on_disk,
    open_garage,
    upload,
    url,
)
from fastapi.testclient import TestClient
from identity_support import FakeClock, at_once

from app.config import Settings
from app.container import Container
from app.contexts.documents.domain.document import Document, DocumentKind, RepeatedFileError
from app.contexts.documents.domain.settings import DocumentSettings
from app.contexts.identity.domain.account import Account
from app.platform.audit import SqlAuditLog
from app.platform.db import unit_of_work
from app.shared.errors import PermissionDeniedError
from app.shared.pagination import Page
from app.shared.principal import Principal, Role

pytestmark = pytest.mark.usefixtures("no_initial_models")

Upload = Callable[..., Document]


@pytest.fixture
def garages(app_container: Container) -> list[Garage]:
    model = add_model(app_container, "Inventado")
    return [open_garage(app_container, name, model) for name in ("Este", "Oeste")]


@pytest.fixture
def east(garages: list[Garage]) -> Principal:
    return _owner(garages[0])


@pytest.fixture
def west(garages: list[Garage]) -> Principal:
    return _owner(garages[1])


@pytest.fixture
def category(app_container: Container) -> str:
    with app_container.taxonomy_reading() as store:
        return store.categories.list_page(Page(1)).items[0].id


@pytest.fixture
def upload_as(app_container: Container, category: str) -> Upload:
    def upload_as(actor: Principal, content: str = "frenos") -> Document:
        return app_container.uploads.upload(
            actor,
            io.BytesIO(a_pdf(content)),
            original_name="frenos.pdf",
            title="Frenos",
            kind=DocumentKind.MANUAL,
            category_id=category,
            is_general=True,
        )

    return upload_as


def _owner(garage: Garage) -> Principal:
    return Principal(garage.account_id, garage.id, Role.OWNER)


def _trashed(container: Container, actor: Principal, document: Document) -> Document:
    return container.documents.change(actor, document.id, {"is_trashed": True})


def test_roles_do_not_depend_on_the_routes(
    app_container: Container, saved: Saved, east: Principal, upload_as: Upload
) -> None:
    """AC-201, aunque una ruta olvidara exigir el rol."""
    document = upload_as(east)
    user = Principal(east.account_id, east.workshop_id, Role.USER)
    before = saved()
    documents = app_container.documents

    for action in (documents.share, documents.unshare, documents.delete):
        with pytest.raises(PermissionDeniedError):
            action(user, document.id)
    for actor in (user, east):
        with pytest.raises(PermissionDeniedError):
            app_container.uploads.change_settings(actor, DocumentSettings(5))

    assert saved() == before


def test_nothing_is_lost_if_the_deletion_fails(
    app_container: Container,
    saved: Saved,
    settings: Settings,
    east: Principal,
    upload_as: Upload,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AC-214: el fichero se borra al final."""

    def fail(*_: object) -> None:
        raise RuntimeError("fallo simulado")

    document = _trashed(app_container, east, upload_as(east))
    before = saved()
    monkeypatch.setattr(SqlAuditLog, "record", fail)

    with pytest.raises(RuntimeError):
        app_container.documents.delete(east, document.id)

    assert saved() == before
    assert [path.read_bytes() for path in on_disk(settings)] == [a_pdf()]


def test_what_is_recorded(
    app_container: Container,
    clock: FakeClock,
    saved: Saved,
    east: Principal,
    upload_as: Upload,
) -> None:
    """AC-215: siempre con el taller del documento."""
    documents = app_container.documents
    admin = Principal(east.account_id, "otro", Role.ADMIN)
    document = upload_as(east)
    documents.change(east, document.id, {"title": "Frenos traseros"})
    assert saved()["audit_log"] == []

    documents.share(east, document.id)
    documents.change(east, document.id, {"title": "Frenos"})
    documents.change(admin, document.id, {"title": "Frenos"})
    documents.change(admin, document.id, {"title": "Corregido"})
    documents.unshare(east, document.id)
    _trashed(app_container, east, document)
    documents.delete(east, document.id)

    rows = saved()["audit_log"]
    assert {row.action for row in rows} == {
        "document.shared",
        "document.corrected",
        "document.unshared",
        "document.deleted",
    }
    assert len(rows) == 4
    for row in rows:
        assert (row.target_id, row.workshop_id) == (document.id, east.workshop_id)
        assert (row.actor_account_id, row.occurred_at) == (east.account_id, clock())


@pytest.mark.parametrize("_attempt", range(3))
def test_same_file_uploaded_twice_at_once(
    settings: Settings, app_container: Container, east: Principal, upload_as: Upload, _attempt: int
) -> None:
    """AC-105."""

    def upload_once() -> str:
        try:
            return upload_as(east).id
        except RepeatedFileError as error:
            return f"ya esta: {error.details['existing_id']}"

    results = at_once(2, upload_once)

    [document] = app_container.documents.list_page(east, None, ALL, Page()).items
    assert set(results) == {document.id, f"ya esta: {document.id}"}
    assert len(on_disk(settings)) == 1


@pytest.mark.parametrize("attempt", range(6))
def test_deleting_while_others_upload_the_same(
    app_container: Container,
    settings: Settings,
    east: Principal,
    west: Principal,
    upload_as: Upload,
    attempt: int,
) -> None:
    """AC-106: sea cual sea el orden, el documento nuevo conserva su fichero."""
    old = _trashed(app_container, east, upload_as(east))

    def delete() -> None:
        app_container.documents.delete(east, old.id)

    def upload_same() -> None:
        upload_as(west)

    actions = iter([delete, upload_same] if attempt % 2 else [upload_same, delete])
    at_once(2, lambda: next(actions)())

    [new] = app_container.documents.list_page(west, None, ALL, Page()).items
    opened = app_container.documents.open_file(west, new.id)
    assert [opened.source] == on_disk(settings)
    assert on_disk(settings)[0].read_bytes() == a_pdf()


def test_private_data_never_reaches_the_log(
    app_container: Container,
    signed_in: Callable[..., TestClient],
    paco: Account,
    saved: Saved,
    category: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-216: ni al fallar la base de datos."""
    owner = signed_in(paco.username)
    private = {"title": "Título inventado", "description": "Descripción inventada"}
    document = upload(owner, category, a_pdf(), "nombre-inventado.pdf", **private).json()
    refused = upload(owner, category, a_pdf("otro"), "nombre-inventado.pdf", **private, kind="x")
    assert refused.status_code == 422
    assert owner.get(url(document, "/file")).status_code == 200
    assert owner.put(url(document, "/sharing")).status_code == 204
    audited = str(saved()["audit_log"])
    with unit_of_work(app_container.session_factory) as session:
        session.execute(sa.text("ALTER TABLE document RENAME COLUMN description TO other"))
    failed = upload(owner, category, a_pdf("otro"), "nombre-inventado.pdf", **private)

    log = capsys.readouterr().out
    assert failed.status_code == 500
    assert "document" in log
    for text in (*private.values(), "nombre-inventado"):
        assert text not in log
        assert text not in audited
        assert text not in refused.text + failed.text
