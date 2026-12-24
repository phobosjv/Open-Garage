"""Ayudas para buscar documentos. Todo es inventado (TEST-R006)."""

from __future__ import annotations

from datetime import UTC, datetime

import sqlalchemy as sa
from documents_support import Json, a_pdf, upload, url
from fastapi.testclient import TestClient
from vehicles_support import a_model, a_unit, add

from app.container import Container
from app.contexts.documents.domain.preparation import (
    PageText,
    PreparedText,
    TextOrigin,
    TextSource,
)
from app.contexts.taxonomy.domain.category import Category
from app.contexts.vehicles.domain.vehicle_model import VehicleModel
from app.platform.db import unit_of_work
from app.shared.pagination import MAX_LIMIT, Page
from app.shared.programs import Engine

SEARCHES = "/api/v1/document-searches"
SOURCE = TextSource(
    TextOrigin.NATIVE, Engine("inventado", "1"), datetime(2026, 12, 24, 10, 0, tzinfo=UTC)
)
INDEXES = ("document_text_index", "document_details_index", "annotation_index")


def searched(
    browser: TestClient, text: str | None = None, query: str = "", **terms: object
) -> Json:
    sent = terms if text is None else {"text": text, **terms}
    response = browser.post(SEARCHES + query, json=sent)
    assert response.status_code == 200, response.text
    body: Json = response.json()
    return body


def results(browser: TestClient, text: str | None = None, **terms: object) -> list[Json]:
    body = searched(browser, text, **terms)
    items: list[Json] = body["items"]  # type: ignore[assignment]
    assert body["total"] == len(items)
    return items


def titles(browser: TestClient, text: str | None = None, **terms: object) -> list[object]:
    """En el orden en que salen."""
    return [each["document"]["title"] for each in results(browser, text, **terms)]  # type: ignore[index]


def fits(
    browser: TestClient, text: str | None = None, **terms: object
) -> list[tuple[object, object]]:
    items = results(browser, text, **terms)
    return [(each["document"]["title"], each["fit"]) for each in items]  # type: ignore[index]


def inside(browser: TestClient, text: str, **terms: object) -> list[tuple[object, object, object]]:
    """De cada coincidencia del unico documento que sale: de donde es, la pagina y lo marcado."""
    [found] = results(browser, text, in_text=True, **terms)
    return [
        (
            match["source"],
            match["page"],
            [each["text"] for each in match["fragments"] if each["is_match"]],
        )
        for match in found["matches"]  # type: ignore[attr-defined]
    ]


def shelved(browser: TestClient, category_id: str, title: str, **data: object) -> Json:
    """Un documento con ese titulo y un nombre de fichero que no dice nada."""
    created = upload(browser, category_id, a_pdf(title), "x.pdf", title=title, **data)
    assert created.status_code == 201, created.text
    document: Json = created.json()
    return document


def write_pages(container: Container, document: Json, *texts: str) -> None:
    """Como lo deja el worker al terminar."""
    pages = [
        PageText(position=position, text=text, source=SOURCE)
        for position, text in enumerate(texts, 1)
    ]
    with container.documents_transaction() as store:
        found = store.preparations.find(str(document["id"]))
        assert found is not None
        assert store.preparations.replace(found.workshop_id, found.id, PreparedText(pages=pages))


def annotate(browser: TestClient, document: Json, text: str, page: int | None = None) -> Json:
    created = browser.post(url(document, "/annotations"), json={"text": text, "page": page})
    assert created.status_code == 201, created.text
    note: Json = created.json()
    return note


def new_model(container: Container, **data: object) -> VehicleModel:
    model = a_model(**data)
    add(container.vehicles_transaction, model)
    return model


def new_car(container: Container, workshop_id: str, model: VehicleModel, alias: str) -> str:
    unit = a_unit(workshop_id, model, alias=alias)
    add(container.vehicles_transaction, unit)
    return unit.id


def category_named(container: Container, name: str) -> Category:
    with container.taxonomy_reading() as store:
        every = store.categories.list_page(Page(MAX_LIMIT)).items
    return next(category for category in every if category.name == name)


def assert_index_is_right(container: Container) -> None:
    """Lo comprueba el propio SQLite, y que no sobre ni falte ninguna entrada (SEA-R010)."""
    with unit_of_work(container.session_factory) as session:
        for name in INDEXES:
            check = f"INSERT INTO {name}({name}, rank) VALUES ('integrity-check', 1)"
            session.execute(sa.text(check))
        details = "SELECT title, description, original_name, {} FROM {} ORDER BY 4"
        kept = session.execute(sa.text(details.format("id", "document"))).all()
        indexed = details.format("document_id", "document_details_index")
        assert session.execute(sa.text(indexed)).all() == kept
        notes = "SELECT text, {} FROM {} ORDER BY 2"
        kept = session.execute(sa.text(notes.format("id", "annotation"))).all()
        indexed = notes.format("annotation_id", "annotation_index")
        assert session.execute(sa.text(indexed)).all() == kept
