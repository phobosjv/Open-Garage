"""Los avisos de lo que caduca: la lista y el de cada documento (DOC-R018, DOC-R019)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from documents_support import url
from fastapi.testclient import TestClient
from identity_support import NOW, FakeClock
from search_support import new_car, new_model, shelved

from app.config import Settings
from app.container import Container
from app.contexts.identity.domain.account import Account
from app.contexts.taxonomy.domain.category import Category
from app.shared.pagination import MAX_LIMIT, Page

EXPIRING = "/api/v1/expiring-documents"
TODAY = NOW.date()
Json = dict[str, object]
NewCar = Callable[[str], str]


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


@pytest.fixture
def car(no_initial_models: None, app_container: Container, paco: Account) -> NewCar:
    """Antes, sin la lista de partida: el modelo de prueba es uno de ella."""
    model = new_model(app_container)
    return lambda alias: new_car(app_container, paco.workshop_id, model, alias)


def test_what_expires_soon(owner: TestClient, category: str, car: NewCar) -> None:
    """AC-020. Cada uno con su coche, para que ninguno tape a otro."""
    offsets = {"Ayer": -1, "Hoy": 0, "En 30 días": 30, "En 31 días": 31, "Sin caducidad": None}
    cars = {title: car(f"Coche de {title}") for title in offsets}
    shelf = {
        title: shelved(
            owner,
            category,
            title,
            expires_on=None if offset is None else day(offset),
            vehicle_ids=[cars[title]],
        )
        for title, offset in offsets.items()
    }

    assert expiring(owner) == [("Ayer", "expired"), ("Hoy", "soon"), ("En 30 días", "soon")]
    first = owner.get(EXPIRING).json()["items"][0]
    assert first["document"] == owner.get(url(shelf["Ayer"])).json()
    assert first["vehicles"] == [{"id": cars["Ayer"], "alias": "Coche de Ayer"}]
    notices = {title: notice(owner, document) for title, document in shelf.items()}
    assert notices == {
        "Ayer": "expired",
        "Hoy": "soon",
        "En 30 días": "soon",
        "En 31 días": None,
        "Sin caducidad": None,
    }
    page = owner.get(EXPIRING, params={"limit": 1, "offset": 1}).json()
    assert (page["total"], page["limit"], page["offset"]) == (3, 1, 1)
    assert [item["document"]["title"] for item in page["items"]] == ["Hoy"]


@pytest.fixture
def branch(app_container: Container) -> tuple[str, str]:
    """Una categoria con una subcategoria suya."""
    with app_container.taxonomy_reading() as store:
        every: list[Category] = list(store.categories.list_page(Page(MAX_LIMIT)).items)
    child = next(each for each in every if each.parent_id is not None)
    assert child.parent_id is not None
    return child.parent_id, child.id


def test_a_newer_one_covers_the_old_one(
    owner: TestClient, branch: tuple[str, str], car: NewCar
) -> None:
    """AC-021."""
    parent, child = branch
    red = car("Rojo")
    old = shelved(owner, parent, "ITV de 2025", expires_on=day(-10), vehicle_ids=[red])
    shelved(owner, child, "ITV en una subcategoría", expires_on=day(400), vehicle_ids=[red])
    assert expiring(owner) == [("ITV de 2025", "expired")]

    new = shelved(owner, parent, "ITV de 2026", expires_on=day(365), vehicle_ids=[red])
    assert expiring(owner) == []
    assert notice(owner, old) is None

    assert owner.patch(url(new), json={"is_trashed": True}).status_code == 200
    assert expiring(owner) == [("ITV de 2025", "expired")]
    assert notice(owner, old) == "expired"


def test_what_expires_in_one_car(owner: TestClient, category: str, car: NewCar) -> None:
    """AC-022."""
    red, blue = car("Rojo"), car("Azul")
    shelved(owner, category, "Seguro del rojo", expires_on=day(5), vehicle_ids=[red])
    shelved(owner, category, "Seguro del azul", expires_on=day(6), vehicle_ids=[blue])

    assert expiring(owner, vehicle_id=red) == [("Seguro del rojo", "soon")]
    assert expiring(owner, vehicle_id=blue) == [("Seguro del azul", "soon")]
    assert expiring(owner) == [("Seguro del rojo", "soon"), ("Seguro del azul", "soon")]


def test_the_same_day_goes_by_upload(
    owner: TestClient, category: str, car: NewCar, clock: FakeClock
) -> None:
    """El orden de la ruta: el mismo dia, del que se subio antes. Solo hacia atras: la sesion."""
    clock.now = NOW - timedelta(hours=1)
    shelved(owner, category, "Subido antes", expires_on=day(3), vehicle_ids=[car("Uno")])
    clock.now = NOW - timedelta(hours=2)
    shelved(owner, category, "Subido aun antes", expires_on=day(3), vehicle_ids=[car("Dos")])

    assert expiring(owner) == [("Subido aun antes", "soon"), ("Subido antes", "soon")]


@pytest.fixture
def in_madrid(settings: Settings) -> None:
    """Antes de crear la aplicacion, que toma la zona al arrancar."""
    settings.tz = "Europe/Madrid"


def test_today_is_the_day_in_the_zone(
    in_madrid: None,
    signed_in: Callable[..., TestClient],
    paco: Account,
    category: str,
    clock: FakeClock,
) -> None:
    """AC-125. Se entra despues de mover el reloj: hacia delante, la sesion caducaria."""
    clock.now = datetime(2027, 3, 3, 23, 30, tzinfo=UTC)
    browser = signed_in(paco.username)
    document = shelved(browser, category, "ITV", expires_on="2027-03-03")

    assert expiring(browser) == [("ITV", "expired")]
    assert notice(browser, document) == "expired"

    clock.now = datetime(2027, 3, 3, 22, 30, tzinfo=UTC)
    assert expiring(browser) == [("ITV", "soon")]
    assert notice(browser, document) == "soon"
