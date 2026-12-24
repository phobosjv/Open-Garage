"""Buscar coches del taller. Matriculas y VIN son inventados (TEST-R006)."""

from __future__ import annotations

from collections.abc import Callable

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from vehicles_support import VIN, a_model, a_unit, add

from app.container import Container
from app.contexts.identity.domain.account import Account
from app.platform.db import unit_of_work
from app.shared.pagination import Page
from app.shared.search import search_words

pytestmark = pytest.mark.usefixtures("no_initial_models")

SignIn = Callable[..., TestClient]
Saved = Callable[[], dict[str, list[sa.Row]]]
Json = dict[str, object]

SEARCHES = "/api/v1/vehicle-searches"
VEHICLES = "/api/v1/vehicles"
NOTES = "Bastidor TT-9041.\nTiene un ruido"


@pytest.fixture
def cars(container: Container, paco: Account) -> Callable[..., None]:
    """Da de alta uno por cada alias, con los mismos datos, en el taller que se diga."""
    model = a_model(brand="Citroën", name="CX-5", engine_code="ALH")
    add(container.vehicles_transaction, model)

    def create(*aliases: str, workshop_id: str = paco.workshop_id, **data: object) -> None:
        units = (a_unit(workshop_id, model, alias=alias, **data) for alias in aliases)
        add(container.vehicles_transaction, *units)

    return create


def _found(browser: TestClient, text: str, query: str = "") -> list[object]:
    response = browser.post(SEARCHES + query, json={"text": text})
    assert response.status_code == 200
    return [car["alias"] for car in response.json()["items"]]


@pytest.mark.parametrize(
    "text",
    [
        *("rójo", "la furgo de Paco", "0000", "0000 bbb", "0000-BBB", "bbb"),
        *(VIN, VIN[-6:], "citroen", "cx5", "cx-5 rojo", "alh", "TT9041", "9041 ruido"),
    ],
)
def test_car_is_found_by_whatever_is_remembered(
    owner: TestClient, cars: Callable[..., None], text: str
) -> None:
    """AC-008."""
    cars("Furgo Rojo de Paco", plate="0000BBB", vin=VIN, notes=NOTES)
    cars("Otro")

    assert _found(owner, text) == (
        ["Furgo Rojo de Paco", "Otro"]
        if text in ("citroen", "cx5", "alh")
        else ["Furgo Rojo de Paco"]
    )


@pytest.mark.parametrize("text", ["rojo azul", "1111", "seat", "color"])
def test_every_word_counts(owner: TestClient, cars: Callable[..., None], text: str) -> None:
    cars("Furgo rojo", plate="0000BBB", color="Color inventado")

    assert _found(owner, text) == []


def test_found_car_is_like_any_other(owner: TestClient, cars: Callable[..., None]) -> None:
    cars("Rojo", plate="0000BBB")

    found = owner.post(SEARCHES, json={"text": "rojo"}).json()

    assert found == {"items": owner.get(VEHICLES).json()["items"], "total": 1} | {
        "limit": 50,
        "offset": 0,
    }


def test_archived_cars_go_last(owner: TestClient, cars: Callable[..., None]) -> None:
    """AC-114."""
    cars("Rojo 1", is_archived=True)
    cars("rojo 3", "Rojo 2")

    assert _found(owner, "rojo") == ["Rojo 2", "rojo 3", "Rojo 1"]


def test_search_comes_in_pages(owner: TestClient, cars: Callable[..., None]) -> None:
    cars("Rojo 1", "Rojo 2", "Rojo 3", "Azul")

    page = owner.post(f"{SEARCHES}?limit=2&offset=1", json={"text": "rojo"}).json()

    assert [car["alias"] for car in page["items"]] == ["Rojo 2", "Rojo 3"]
    assert (page["total"], page["limit"], page["offset"]) == (3, 2, 1)
    assert _found(owner, "rojo", "?offset=3") == []


def test_each_workshop_only_finds_its_own(
    owner: TestClient,
    signed_in: SignIn,
    container: Container,
    cars: Callable[..., None],
    ana: Account,
    paco: Account,
) -> None:
    """AC-201 y TEST-R010: tampoco el `admin`."""
    cars("Rojo de Paco", plate="0000BBB")
    cars("Rojo de Ana", workshop_id=ana.workshop_id, plate="0000BBB")

    for browser, own in ((owner, "Rojo de Paco"), (signed_in(ana.username), "Rojo de Ana")):
        for text in ("rojo", "0000bbb", "citroen"):
            found = browser.post(SEARCHES, json={"text": text}).json()
            assert ([car["alias"] for car in found["items"]], found["total"]) == ([own], 1)
    with container.vehicles_reading() as store:
        found = store.units.search(paco.workshop_id, search_words("ana"), Page())
    assert (found.items, found.total) == ([], 0)


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"text": "¿?"}, "body.text"),
        ({"text": "secreto" * 30}, "body.text"),
        ({"text": "1 2 3 4 5 6 7 8 9 10 secreto"}, "body.text"),
        ({"text": None}, "body.text"),
        ({}, "body.text"),
        ({"text": "secreto", "workshop_id": "otro"}, "body.workshop_id"),
    ],
)
def test_search_that_makes_no_sense_is_rejected(owner: TestClient, body: Json, field: str) -> None:
    """AC-205."""
    rejected = owner.post(SEARCHES, json=body)

    error = rejected.json()["error"]
    assert (rejected.status_code, error["code"]) == (422, "validation_error")
    assert error["details"] == {"fields": [field]}
    assert "secreto" not in rejected.text


def test_nothing_is_kept_about_a_search(
    app_container: Container,
    owner: TestClient,
    cars: Callable[..., None],
    saved: Saved,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-207: ni al fallar la base de datos."""
    cars("Palabrarara")
    before = saved()

    assert _found(owner, "palabrarara") == ["Palabrarara"]
    assert saved() == before
    with unit_of_work(app_container.session_factory) as session:
        session.execute(sa.text("ALTER TABLE vehicle_unit RENAME COLUMN notes TO other"))
    failed = owner.post(SEARCHES, json={"text": "palabrarara"})

    log = capsys.readouterr().out
    assert failed.status_code == 500
    assert "/api/v1/vehicle-searches" in log
    assert "palabrarara" not in (log + failed.text).lower()
