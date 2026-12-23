"""Los modelos y sus marcas, por HTTP."""

from __future__ import annotations

from collections.abc import Callable

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from httpx import Response

from app.contexts.identity.domain.account import Account
from app.shared.principal import Role

pytestmark = pytest.mark.usefixtures("no_initial_models")

SignIn = Callable[..., TestClient]
AddAccount = Callable[..., Account]
Saved = Callable[[], dict[str, list[sa.Row]]]
Json = dict[str, object]

BRANDS = "/api/v1/vehicle-brands"
MODELS = "/api/v1/vehicle-models"
VEHICLES = "/api/v1/vehicles"
CODES = {403: "permission_denied", 404: "not_found", 409: "conflict", 422: "validation_error"}
IBIZA: Json = {
    "kind": "car",
    "brand": "SEAT",
    "name": "Ibiza",
    "year_from": 1999,
    "year_to": 2002,
    "fuel": "diesel",
    "displacement_cc": 1896,
    "power_cv": 90,
}


@pytest.fixture
def admin(signed_in: SignIn, ana: Account) -> TestClient:
    return signed_in(ana.username)


@pytest.fixture
def lola(signed_in: SignIn, add_account: AddAccount, paco: Account) -> TestClient:
    """Una cuenta `user` de otro taller."""
    add_account(paco.workshop_id, "lola")
    return signed_in("lola")


def _create(browser: TestClient, **changes: object) -> str:
    created = browser.post(MODELS, json=IBIZA | changes)
    assert created.status_code == 201
    return str(created.json()["id"])


def _change(browser: TestClient, model_id: str, **changes: object) -> Response:
    return browser.patch(f"{MODELS}/{model_id}", json=changes)


def _items(browser: TestClient, path: str = MODELS, **params: object) -> list[Json]:
    found = browser.get(path, params=params)  # type: ignore[arg-type]
    assert found.status_code == 200
    items: list[Json] = found.json()["items"]
    return items


def _assert_refused(response: Response, status: int, **details: object) -> None:
    error = response.json()["error"]
    expected = (status, CODES[status], details)
    assert (response.status_code, error["code"], error["details"]) == expected


# --- Consultar


@pytest.mark.parametrize("role", list(Role))
def test_any_account_creates_a_model_for_everyone(
    admin: TestClient, signed_in: SignIn, add_account: AddAccount, paco: Account, role: Role
) -> None:
    """AC-001."""
    add_account(paco.workshop_id, "marta", role)

    created = signed_in("marta").post(MODELS, json=IBIZA | {"name": " Ibiza  "})

    model = created.json()
    assert created.status_code == 201
    assert model == IBIZA | {"id": model["id"], "engine_code": None}
    assert admin.get(f"{MODELS}/{model['id']}").json() == model
    assert _items(admin) == [model]


def test_models_are_searched_and_filtered(lola: TestClient) -> None:
    """AC-006 y AC-114."""
    _create(lola)
    _create(lola, brand="Citroën", name="Jumpy", kind="van", engine_code="DV6-U")

    def names(**params: object) -> list[object]:
        return [model["name"] for model in _items(lola, **params)]

    assert names() == ["Jumpy", "Ibiza"]
    assert names(q="IBIZA seat") == ["Ibiza"]
    assert names(q="dv6u") == ["Jumpy"]
    assert names(q="s%t") == []
    assert names(brand="citroen") == ["Jumpy"]
    assert names(kind="car") == ["Ibiza"]
    assert names(kind="car", brand="citroen") == []


def test_invalid_filters_are_rejected(lola: TestClient) -> None:
    _assert_refused(lola.get(MODELS, params={"q": "x" * 101}), 422, fields=["query.q"])
    _assert_refused(lola.get(MODELS, params={"kind": "tractor"}), 422, fields=["query.kind"])


def test_brands_are_listed_once_and_in_pages(lola: TestClient) -> None:
    """AC-007."""
    for brand, name in (("SEAT", "Ibiza"), ("SEAT", "León"), ("BMW", "Serie 3"), ("Audi", "A3")):
        _create(lola, brand=brand, name=name)

    page = lola.get(BRANDS, params={"limit": 2, "offset": 1}).json()

    assert page == {
        "items": [{"name": "BMW"}, {"name": "SEAT"}],
        "total": 3,
        "limit": 2,
        "offset": 1,
    }


@pytest.mark.parametrize("path", [BRANDS, MODELS, f"{MODELS}/1", VEHICLES, f"{VEHICLES}/1"])
def test_session_is_required(
    app_container: object, new_browser: Callable[[], TestClient], path: str
) -> None:
    assert new_browser().get(path).status_code == 401


# --- Crear


def test_repeated_model_says_which_one_it_is(lola: TestClient, saved: Saved) -> None:
    """AC-101."""
    existing = _create(lola, brand="Mazda", name="CX-5")
    before = saved()

    refused = lola.post(MODELS, json=IBIZA | {"brand": "MAZDA", "name": "cx5"})

    _assert_refused(refused, 409, existing_id=existing)
    assert saved() == before


def test_known_brand_keeps_its_spelling(lola: TestClient) -> None:
    """AC-103."""
    _create(lola)

    created = lola.post(MODELS, json=IBIZA | {"brand": "séat", "name": "León"})

    assert created.json()["brand"] == "SEAT"
    assert _items(lola, BRANDS) == [{"name": "SEAT"}]


@pytest.mark.parametrize(
    ("changes", "fields"),
    [
        ({"brand": ""}, ["body.brand"]),
        ({"name": "x" * 61}, ["body.name"]),
        ({"name": None}, ["body.name"]),
        ({"kind": "tractor"}, ["body.kind"]),
        ({"fuel": "carbon"}, ["body.fuel"]),
        ({"year_from": 1949}, ["body.year_from"]),
        ({"year_to": 1998}, ["body.year_to"]),
        ({"year_to": 10**30}, ["body.year_to"]),
        ({"fuel": "electric"}, ["body.displacement_cc"]),
        ({"displacement_cc": None, "power_cv": None}, ["body.displacement_cc", "body.power_cv"]),
        ({"id": "elegido"}, ["body.id"]),
        ({"workshop_id": "otro"}, ["body.workshop_id"]),
    ],
)
def test_invalid_model_is_not_created(
    lola: TestClient, saved: Saved, changes: Json, fields: list[str]
) -> None:
    """AC-205."""
    before = saved()

    refused = lola.post(MODELS, json=IBIZA | changes)

    _assert_refused(refused, 422, fields=fields)
    assert "x" * 61 not in refused.text
    assert saved() == before


# --- Corregir


def test_correction_reaches_the_cars_of_every_workshop(admin: TestClient, lola: TestClient) -> None:
    """AC-008."""
    model_id = _create(lola)
    for browser in (admin, lola):
        browser.post(VEHICLES, json={"alias": "Uno", "model_id": model_id})

    corrected = _change(admin, model_id, power_cv=110, year_to=None)

    assert corrected.status_code == 200
    assert corrected.json() == IBIZA | {
        "id": model_id,
        "power_cv": 110,
        "year_to": None,
        "engine_code": None,
    }
    for browser in (admin, lola):
        assert [car["model"] for car in _items(browser, VEHICLES)] == [corrected.json()]


def test_brand_is_respelled_in_all_its_models(admin: TestClient) -> None:
    """AC-104."""
    first = _create(admin, brand="Citroen", name="C3")
    _create(admin, brand="Citroen", name="C4")
    _create(admin)

    assert _change(admin, first, brand="Citroën").json()["brand"] == "Citroën"

    assert [model["brand"] for model in _items(admin)] == ["Citroën", "Citroën", "SEAT"]


def test_moving_to_a_known_brand_keeps_its_spelling(admin: TestClient) -> None:
    _create(admin, brand="Volkswagen", name="Golf")
    wrong = _create(admin, brand="VW", name="Polo")

    assert _change(admin, wrong, brand="volkswagen").json()["brand"] == "Volkswagen"

    assert _items(admin, BRANDS) == [{"name": "Volkswagen"}]


def test_repeated_change_is_accepted_and_not_recorded(admin: TestClient, saved: Saved) -> None:
    """AC-110."""
    model_id = _create(admin)
    before = saved()

    assert _change(admin, model_id, **IBIZA).status_code == 200
    assert saved() == before


@pytest.mark.parametrize(
    ("changes", "fields"),
    [
        ({}, ["body"]),
        ({"brand": None}, ["body.brand"]),
        ({"kind": None}, ["body.kind"]),
        ({"name": None}, ["body.name"]),
        ({"year_from": None}, ["body.year_from"]),
        ({"fuel": None}, ["body.fuel"]),
        ({"name": "-"}, ["body.name"]),
        ({"year_from": 2003}, ["body.year_to"]),
        ({"power_cv": None}, ["body.power_cv"]),
        ({"name": "Otro", "id": "elegido"}, ["body.id"]),
    ],
)
def test_invalid_correction_changes_nothing(
    admin: TestClient, saved: Saved, changes: Json, fields: list[str]
) -> None:
    """AC-205 y AC-208."""
    model_id = _create(admin)
    before = saved()

    _assert_refused(_change(admin, model_id, **changes), 422, fields=fields)
    assert saved() == before


def test_correction_cannot_repeat_another_model(admin: TestClient, saved: Saved) -> None:
    existing, other = _create(admin), _create(admin, power_cv=110)
    before = saved()

    _assert_refused(_change(admin, other, power_cv=90), 409, existing_id=existing)
    assert saved() == before


# --- Borrar


def test_deleted_model_can_be_created_again(admin: TestClient) -> None:
    """AC-009 y AC-207."""
    model_id = _create(admin)

    deleted = admin.delete(f"{MODELS}/{model_id}")

    assert (deleted.status_code, deleted.content) == (204, b"")
    assert _items(admin) == []
    _assert_refused(admin.get(f"{MODELS}/{model_id}"), 404)
    _assert_refused(_change(admin, model_id, name="Otro"), 404)
    _assert_refused(admin.delete(f"{MODELS}/{model_id}"), 404)
    assert _create(admin) != model_id


def test_model_with_cars_needs_a_replacement(
    admin: TestClient, lola: TestClient, saved: Saved
) -> None:
    """AC-204: tampoco si el unico coche esta archivado, y no dice cuantos ni de quien."""
    model_id = _create(lola)
    car = lola.post(VEHICLES, json={"alias": "El de Lola", "model_id": model_id}).json()
    lola.patch(f"{VEHICLES}/{car['id']}", json={"is_archived": True})
    before = saved()

    refused = admin.delete(f"{MODELS}/{model_id}")

    _assert_refused(refused, 409, fields=["query.replacement_id"])
    message = refused.json()["error"]["message"]
    assert message == "Hay coches de este modelo. Elige otro para ellos antes de borrarlo"
    for wrong in (model_id, "no-existe"):
        refused = admin.delete(f"{MODELS}/{model_id}", params={"replacement_id": wrong})
        _assert_refused(refused, 422, fields=["query.replacement_id"])
    assert saved() == before


def test_joining_two_models_moves_the_cars_of_every_workshop(
    admin: TestClient, lola: TestClient
) -> None:
    """AC-010."""
    wrong, right = _create(lola), _create(lola, power_cv=110)
    before = {}
    for browser, archived in ((admin, False), (lola, True)):
        car = browser.post(VEHICLES, json={"alias": "Uno", "model_id": wrong}).json()
        path = f"{VEHICLES}/{car['id']}"
        before[browser, path] = browser.patch(path, json={"is_archived": archived}).json()

    deleted = admin.delete(f"{MODELS}/{wrong}", params={"replacement_id": right})

    assert (deleted.status_code, deleted.content) == (204, b"")
    model = admin.get(f"{MODELS}/{right}").json()
    for (browser, path), car in before.items():
        assert browser.get(path).json() == car | {"model": model}


@pytest.mark.parametrize("method", ["PATCH", "DELETE"])
@pytest.mark.parametrize("role", [Role.USER, Role.OWNER])
def test_only_the_admin_corrects_a_model(
    signed_in: SignIn, add_account: AddAccount, paco: Account, role: Role, method: str
) -> None:
    """AC-201: ni siquiera quien lo ha creado."""
    add_account(paco.workshop_id, "marta", role)
    browser = signed_in("marta")
    model_id = _create(browser)

    _assert_refused(browser.request(method, f"{MODELS}/{model_id}", json={"power_cv": 1}), 403)
    assert [model["power_cv"] for model in _items(browser)] == [90]
