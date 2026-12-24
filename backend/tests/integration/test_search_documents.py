"""Buscar documentos por sus datos, por HTTP. Todo es inventado (TEST-R006)."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from documents_support import a_pdf, upload, url
from fastapi.testclient import TestClient
from identity_support import FakeClock
from search_support import (
    category_named,
    new_car,
    new_model,
    results,
    searched,
    shelved,
    titles,
)

from app.container import Container
from app.contexts.identity.domain.account import Account

pytestmark = pytest.mark.usefixtures("no_initial_models")

SignIn = Callable[..., TestClient]


@pytest.fixture
def pads(app_container: Container) -> str:
    """«Discos y pastillas», que cuelga de «Frenos»."""
    return category_named(app_container, "Discos y pastillas").id


@pytest.mark.parametrize(
    "text",
    [
        *("frenos", "manual frenos", "pastillas seat", "inventada", "ibiza", "asv"),
        *("sistema de seat", "ibiza asv manual freno pastilla", "SISTÉMA"),
    ],
)
def test_document_is_found_by_its_data(
    app_container: Container, owner: TestClient, pads: str, text: str
) -> None:
    """AC-001."""
    seat = new_model(app_container, engine_code="ASV")
    shelved(
        owner, pads, "Sistema de frenos", description="Una prueba inventada", model_ids=[seat.id]
    )
    shelved(owner, category_named(app_container, "Horquilla").id, "Otra cosa", kind="guide")

    [found] = results(owner, text)

    assert found["document"] == owner.get(url(found["document"])).json()  # type: ignore[arg-type]
    assert found["document"]["title"] == "Sistema de frenos"  # type: ignore[index]
    assert (found["fit"], found["match_count"], found["matches"]) == (None, 0, [])


@pytest.mark.parametrize("text", ["frenos renault", "horquilla", "freno esquema", "contenido"])
def test_every_word_must_be_somewhere(owner: TestClient, pads: str, text: str) -> None:
    """AC-001 y SEA-R002."""
    shelved(owner, pads, "Sistema de frenos")

    assert titles(owner, text) == []


def test_category_above_also_counts(app_container: Container, owner: TestClient, pads: str) -> None:
    """AC-002."""
    above = category_named(app_container, "Frenos").id
    shelved(owner, pads, "Uno")
    shelved(owner, above, "Dos")
    shelved(owner, category_named(app_container, "Horquilla").id, "Tres")

    assert sorted(titles(owner, "frenos"), key=str) == ["Dos", "Uno"]
    assert titles(owner, "pastillas") == ["Uno"]


@pytest.mark.parametrize(
    ("kind", "text"),
    [("diagram", "esquemas"), ("datasheet", "fichas tecnicas"), ("bulletin", "boletin")],
)
def test_kind_counts_by_its_name(owner: TestClient, category: str, kind: str, text: str) -> None:
    shelved(owner, category, "Uno", kind=kind)
    shelved(owner, category, "Dos", kind="photo")

    assert titles(owner, text) == ["Uno"]


def test_cars_of_the_workshop_count(
    app_container: Container, owner: TestClient, category: str, paco: Account
) -> None:
    """Su alias y su modelo, pero no la matricula ni nada mas suyo."""
    model = new_model(app_container, brand="Citroën", name="CX-5", engine_code="ALH")
    car = new_car(app_container, paco.workshop_id, model, "La furgo roja")
    shelved(owner, category, "Uno", vehicle_ids=[car])
    shelved(owner, category, "Dos")

    for text in ("furgo", "roja citroen", "cx5", "alh"):
        assert titles(owner, text) == ["Uno"]


def test_own_file_name_counts(owner: TestClient, category: str) -> None:
    created = upload(owner, category, a_pdf("uno"), "manual_embrague-2001.pdf", title="Uno")
    assert created.status_code == 201

    assert titles(owner, "embrague 2001") == ["Uno"]


@pytest.mark.parametrize(
    ("text", "title"),
    [
        ("presion", "Presión de aceite"),
        ("par", "Pares del motor"),
        ("luces", "La luz de cruce"),
        ("inyec", "Inyección directa"),
        ("5W30", "Aceite 5W-30"),
        ("5W30", "Aceite 5W 30"),
        ("cx-5", "Todo sobre el CX5"),
        ("cm3", "De 1900 cm³"),
        ("nº 5", "Tornillo nº 5"),
        ("3a", "Sincronizador de 3ª"),
        ("el par de apriete de la culata", "Par apriete culata"),
        ("de la", "De la A a la Z"),
        ("06A-905-161-B", "Bobina 06A 905 161 B"),
        ('"bobina" AND (nueva*) OR NEAR:-', "Bobina and nueva or near"),
        ("title:bobina ^nueva", "Title bobina nueva"),
    ],
)
def test_index_treats_words_as_agreed(
    owner: TestClient, category: str, text: str, title: str
) -> None:
    """AC-101, AC-102 y AC-103, con el buscador de verdad."""
    shelved(owner, category, title)

    assert titles(owner, text) == [title]


@pytest.mark.parametrize(
    ("text", "title"),
    [
        ("par", "Para todos"),
        ("gas", "Un gasto"),
        ("pares", "Una pared"),
        ("bobina OR nueva", "Bobina"),
        ("bobina NOT nueva", "Bobina"),
        ("06A905161B", "Bobina 06A 905 161 B"),
    ],
)
def test_index_is_as_strict_as_agreed(
    owner: TestClient, category: str, text: str, title: str
) -> None:
    """AC-101 y AC-103."""
    shelved(owner, category, title)

    assert titles(owner, text) == []


def test_title_goes_first_and_then_the_newest(
    owner: TestClient, category: str, clock: FakeClock
) -> None:
    """AC-104."""
    for title, description in (
        ("Bobina vieja", None),
        ("Uno", "Con bobina"),
        ("Bobina nueva", None),
        ("Dos", "Con bobina"),
        ("Bobina", "Nueva"),
    ):
        clock.advance(minutes=1)
        shelved(owner, category, title, description=description)

    assert titles(owner, "bobina") == ["Bobina", "Bobina nueva", "Bobina vieja", "Dos", "Uno"]
    assert titles(owner, "bobina nueva") == ["Bobina nueva", "Bobina"]


def test_without_words_everything_comes_out(
    owner: TestClient, category: str, clock: FakeClock
) -> None:
    for title in ("Uno", "Dos"):
        clock.advance(minutes=1)
        shelved(owner, category, title)

    assert titles(owner) == ["Dos", "Uno"]
    assert titles(owner, in_text=True) == ["Dos", "Uno"]
    assert searched(owner)["inside_total"] is None


def test_search_comes_in_pages(owner: TestClient, category: str, clock: FakeClock) -> None:
    for number in range(4):
        clock.advance(minutes=1)
        shelved(owner, category, f"Bobina {number}")

    page = searched(owner, "bobina", "?limit=2&offset=1")

    shown = [each["document"]["title"] for each in page["items"]]  # type: ignore[attr-defined]
    assert shown == ["Bobina 2", "Bobina 1"]
    assert (page["total"], page["limit"], page["offset"]) == (4, 2, 1)
    beyond = searched(owner, "bobina", "?offset=4")
    assert (beyond["items"], beyond["total"], beyond["inside_total"]) == ([], 4, None)


def test_changes_are_found_at_once(
    app_container: Container, owner: TestClient, signed_in: SignIn, pads: str, ana: Account
) -> None:
    """AC-111."""
    model = new_model(app_container, name="Inventado")
    document = shelved(owner, pads, "Bobina", description="Vieja", model_ids=[model.id])
    admin = signed_in(ana.username)

    assert owner.patch(url(document), json={"title": "Bujía"}).status_code == 200
    new_name = {"name": "Mordazas"}
    assert admin.patch(f"/api/v1/categories/{pads}", json=new_name).status_code == 200
    renamed = {"name": "Corregido"}
    assert admin.patch(f"/api/v1/vehicle-models/{model.id}", json=renamed).status_code == 200

    for text in ("bujia", "mordazas", "corregido", "vieja"):
        assert titles(owner, text) == ["Bujía"]
    for text in ("bobina", "pastillas", "inventado"):
        assert titles(owner, text) == []
