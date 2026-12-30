"""Casos limite de los avisos de lo que caduca (DOC-R018, DOC-R019)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

import pytest
from documents_support import url
from fastapi.testclient import TestClient
from identity_support import NOW
from search_support import new_car, new_model, shelved

from app.container import Container
from app.contexts.identity.domain.account import Account

EXPIRING = "/api/v1/expiring-documents"
VEHICLES = "/api/v1/vehicles"
TODAY = NOW.date()
Json = dict[str, object]


def day(offset: int) -> str:
    return (TODAY + timedelta(days=offset)).isoformat()


def expiring(browser: TestClient, **params: object) -> list[tuple[object, object]]:
    found = browser.get(EXPIRING, params=params)
    assert found.status_code == 200, found.text
    return [(item["document"]["title"], item["notice"]) for item in found.json()["items"]]


def notice(browser: TestClient, document: Json) -> object:
    found = browser.get(url(document, "/expiry-notice"))
    assert found.status_code == 200, found.text
    return found.json()["notice"]


def changed(browser: TestClient, path: str, **values: object) -> None:
    response = browser.patch(path, json=values)
    assert response.status_code == 200, response.text


@pytest.fixture
def cars(no_initial_models: None, app_container: Container, paco: Account) -> tuple[str, str]:
    """Antes, sin la lista de partida: el modelo de prueba es uno de ella."""
    model = new_model(app_container)
    red, blue = (new_car(app_container, paco.workshop_id, model, each) for each in ("Rojo", "Azul"))
    return red, blue


def test_one_document_for_two_cars(owner: TestClient, category: str, cars: tuple[str, str]) -> None:
    """AC-122. Sus coches, por alias."""
    red, blue = cars
    old = shelved(owner, category, "ITV de los dos", expires_on=day(-3), vehicle_ids=[red, blue])
    listed = owner.get(EXPIRING).json()["items"]
    assert listed[0]["vehicles"] == [{"id": blue, "alias": "Azul"}, {"id": red, "alias": "Rojo"}]

    shelved(owner, category, "ITV del rojo", expires_on=day(365), vehicle_ids=[red])
    assert expiring(owner) == [("ITV de los dos", "expired")]
    assert notice(owner, old) == "expired"

    shelved(owner, category, "ITV del azul", expires_on=day(200), vehicle_ids=[blue])
    assert expiring(owner) == []
    assert notice(owner, old) is None


def test_without_cars_or_with_archived_ones(
    owner: TestClient, category: str, cars: tuple[str, str]
) -> None:
    """AC-123. Uno con algun coche archivado solo lleva los activos.

    «Del rojo» caduca despues: tapa a «De los dos» en el rojo, pero no en el azul.
    """
    red, blue = cars
    shelved(owner, category, "Sin coches", expires_on=day(-5))
    shelved(owner, category, "De los dos", expires_on=day(-4), vehicle_ids=[red, blue])
    archived = shelved(owner, category, "Del rojo", expires_on=day(-3), vehicle_ids=[red])

    changed(owner, f"{VEHICLES}/{red}", is_archived=True)
    assert expiring(owner) == [("Sin coches", "expired"), ("De los dos", "expired")]
    assert owner.get(EXPIRING).json()["items"][1]["vehicles"] == [{"id": blue, "alias": "Azul"}]
    assert notice(owner, archived) is None
    assert expiring(owner, vehicle_id=red) == []

    changed(owner, f"{VEHICLES}/{red}", is_archived=False)
    assert expiring(owner) == [
        ("Sin coches", "expired"),
        ("De los dos", "expired"),
        ("Del rojo", "expired"),
    ]
    assert notice(owner, archived) == "expired"


def test_without_expiry_or_in_the_trash(owner: TestClient, category: str) -> None:
    """AC-124."""
    undated = shelved(owner, category, "Ya no caduca", expires_on=day(-2))
    trashed = shelved(owner, category, "En la papelera", expires_on=day(-1))

    changed(owner, url(undated), expires_on=None)
    changed(owner, url(trashed), is_trashed=True)
    assert expiring(owner) == []
    assert (notice(owner, undated), notice(owner, trashed)) == (None, None)

    changed(owner, url(trashed), is_trashed=False)
    assert expiring(owner) == [("En la papelera", "expired")]


@pytest.fixture
def admin(signed_in: Callable[..., TestClient], ana: Account) -> TestClient:
    """Cuenta `admin`, con su propio taller: el otro."""
    return signed_in(ana.username)


def test_one_shared_by_another_workshop(
    owner: TestClient, admin: TestClient, category: str, cars: tuple[str, str]
) -> None:
    """AC-126. Al otro le avisa sin coches: los que le pone este taller no son suyos."""
    red, _ = cars
    theirs = shelved(admin, category, "ITV compartida", issued_on=day(-400), expires_on=day(-1))
    assert admin.put(url(theirs, "/sharing")).status_code == 204
    assert owner.put(url(theirs, f"/vehicles/{red}")).status_code == 204

    seen = owner.get(url(theirs)).json()
    assert (seen["issued_on"], seen["expires_on"]) == (day(-400), day(-1))
    assert notice(owner, theirs) is None
    assert expiring(owner) == []

    assert notice(admin, theirs) == "expired"
    assert expiring(admin) == [("ITV compartida", "expired")]
    assert admin.get(EXPIRING).json()["items"][0]["vehicles"] == []
