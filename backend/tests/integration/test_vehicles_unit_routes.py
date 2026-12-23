"""Los coches de cada taller, por HTTP. Matriculas y VIN son inventados (TEST-R006)."""

from __future__ import annotations

from collections.abc import Callable

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from httpx import Response
from vehicles_support import VIN

from app.container import Container
from app.contexts.identity.domain.account import Account
from app.platform.db import unit_of_work

pytestmark = pytest.mark.usefixtures("no_initial_models")

SignIn = Callable[..., TestClient]
Saved = Callable[[], dict[str, list[sa.Row]]]
Json = dict[str, object]

MODELS = "/api/v1/vehicle-models"
VEHICLES = "/api/v1/vehicles"
CODES = {404: "not_found", 409: "conflict", 422: "validation_error"}


@pytest.fixture
def admin(signed_in: SignIn, ana: Account) -> TestClient:
    return signed_in(ana.username)


@pytest.fixture
def lola(signed_in: SignIn, add_account: Callable[..., Account], paco: Account) -> TestClient:
    """Una cuenta `user` de otro taller."""
    add_account(paco.workshop_id, "lola")
    return signed_in("lola")


@pytest.fixture
def model(lola: TestClient) -> Json:
    body = {
        "kind": "car",
        "brand": "SEAT",
        "name": "Ibiza",
        "year_from": 1999,
        "year_to": 2002,
        "fuel": "diesel",
        "engine_code": "ALH",
    }
    created: Json = lola.post(MODELS, json=body).json()
    return created


def _create(browser: TestClient, model: Json, **data: object) -> Json:
    created = browser.post(VEHICLES, json={"alias": "Ibiza", "model_id": model["id"]} | data)
    assert created.status_code == 201
    car: Json = created.json()
    return car


def _change(browser: TestClient, car: Json, **changes: object) -> Response:
    return browser.patch(f"{VEHICLES}/{car['id']}", json=changes)


def _items(browser: TestClient, **params: object) -> list[Json]:
    found = browser.get(VEHICLES, params=params)  # type: ignore[arg-type]
    assert found.status_code == 200
    items: list[Json] = found.json()["items"]
    return items


def _assert_refused(response: Response, status: int, **details: object) -> None:
    error = response.json()["error"]
    expected = (status, CODES[status], details)
    assert (response.status_code, error["code"], error["details"]) == expected


# --- Dar de alta y consultar


def test_alias_and_model_are_enough(lola: TestClient, model: Json) -> None:
    """AC-002. No lleva el taller."""
    car = _create(lola, model)

    assert car == {
        "id": car["id"],
        "alias": "Ibiza",
        "model": model,
        "plate": None,
        "vin": None,
        "year": None,
        "mileage_km": None,
        "color": None,
        "notes": None,
        "customer_id": None,
        "photo_url": None,
        "is_archived": False,
        "created_at": "2026-12-22T10:00:00Z",
    }
    assert _items(lola) == [car]


def test_complete_car(lola: TestClient, model: Json) -> None:
    """AC-003 y AC-113: el ano puede caer fuera de los del modelo."""
    data = {"year": 2003, "mileage_km": 214_000, "color": "Rojo", "notes": "Uno\n\ndos"}

    car = _create(lola, model, plate=" 0000-bbb", vin=f" {VIN.lower()} ", **data)

    assert lola.get(f"{VEHICLES}/{car['id']}").json() == car
    assert car == car | data | {"plate": "0000BBB", "vin": VIN}


def test_same_alias_and_plate_are_accepted(lola: TestClient, model: Json) -> None:
    """AC-109."""
    for _ in range(2):
        _create(lola, model, plate="0000BBB")

    assert len(_items(lola)) == 2


def test_cars_are_filtered_by_model_and_paged(lola: TestClient, model: Json) -> None:
    other = lola.post(MODELS, json={**_body(model), "name": "León"}).json()
    cars = [_create(lola, each, alias=alias) for alias, each in (("a", model), ("b", other))]

    page = lola.get(VEHICLES, params={"limit": 1, "offset": 1}).json()

    assert page == {"items": [cars[1]], "total": 2, "limit": 1, "offset": 1}
    assert _items(lola, model_id=model["id"]) == [cars[0]]
    assert _items(lola, model_id="no-existe") == []


def _body(model: Json) -> Json:
    return {key: value for key, value in model.items() if key != "id"}


@pytest.mark.parametrize(
    ("data", "field"),
    [
        ({"alias": " "}, "body.alias"),
        ({"alias": None}, "body.alias"),
        ({"vin": VIN[:-1]}, "body.vin"),
        ({"vin": VIN[:-1] + "O"}, "body.vin"),
        ({"plate": "¿?"}, "body.plate"),
        ({"year": 2028}, "body.year"),
        ({"mileage_km": -1}, "body.mileage_km"),
        ({"mileage_km": 10**30}, "body.mileage_km"),
        ({"color": ""}, "body.color"),
        ({"notes": "n" * 2_001}, "body.notes"),
        ({"model_id": "no-existe"}, "body.model_id"),
        ({"model_id": None}, "body.model_id"),
        ({"is_archived": True}, "body.is_archived"),
        ({"workshop_id": "otro"}, "body.workshop_id"),
    ],
)
def test_invalid_car_is_not_created(
    lola: TestClient, model: Json, saved: Saved, data: Json, field: str
) -> None:
    """AC-203, AC-206 y AC-207."""
    before = saved()

    refused = lola.post(VEHICLES, json={"alias": "Ibiza", "model_id": model["id"]} | data)

    _assert_refused(refused, 422, fields=[field])
    assert VIN[:-1] not in refused.text
    assert "n" * 100 not in refused.text
    assert saved() == before


# --- VIN repetido


@pytest.mark.parametrize(
    ("is_archived", "message"),
    [
        (False, "Ya tienes un coche con ese VIN"),
        (True, "Ya tienes un coche con ese VIN, pero está archivado"),
    ],
)
def test_repeated_vin_says_which_car_has_it(
    lola: TestClient, model: Json, saved: Saved, is_archived: bool, message: str
) -> None:
    """AC-108."""
    first, other = _create(lola, model, vin=VIN), _create(lola, model)
    _change(lola, first, is_archived=is_archived)
    before = saved()

    body = {"alias": "Otro", "model_id": model["id"], "vin": VIN}
    for refused in (lola.post(VEHICLES, json=body), _change(lola, other, vin=VIN)):
        _assert_refused(refused, 409, fields=["body.vin"], existing_id=first["id"])
        assert refused.json()["error"]["message"] == message
        assert VIN not in refused.text
    assert saved() == before


def test_vin_of_another_workshop_goes_unnoticed(
    admin: TestClient, lola: TestClient, model: Json
) -> None:
    """AC-107."""
    _create(admin, model, vin=VIN)

    assert _create(lola, model, vin=VIN)["vin"] == VIN


# --- Modificar y archivar


def test_change_leaves_the_rest_as_it_was(lola: TestClient, model: Json) -> None:
    """AC-004 y AC-110: el VIN no choca consigo mismo."""
    car = _create(lola, model, plate="0000BBB", vin=VIN, mileage_km=214_000, color="Rojo")

    changed = _change(lola, car, mileage_km=215_300, plate=None, vin=VIN)

    assert changed.status_code == 200
    assert changed.json() == car | {"mileage_km": 215_300, "plate": None}
    assert _change(lola, car, plate=None).json() == changed.json()
    assert _items(lola) == [changed.json()]


def test_car_moves_to_another_model(lola: TestClient, model: Json) -> None:
    other = lola.post(MODELS, json={**_body(model), "name": "León"}).json()
    car = _create(lola, model)

    assert _change(lola, car, model_id=other["id"]).json() == car | {"model": other}


def test_archived_car_is_recovered_with_its_data(lola: TestClient, model: Json) -> None:
    """AC-005. Archivado tambien se consulta y se modifica."""
    car = _create(lola, model, plate="0000BBB", vin=VIN, notes="Pierde aceite")

    archived = _change(lola, car, is_archived=True).json()

    assert archived == car | {"is_archived": True}
    assert _items(lola) == []
    assert _items(lola, archived=True) == [archived]
    assert lola.get(f"{VEHICLES}/{car['id']}").json() == archived
    assert _change(lola, car, color="Rojo").json() == archived | {"color": "Rojo"}
    assert _change(lola, car, is_archived=False, color=None).json() == car
    assert (_items(lola), _items(lola, archived=True)) == ([car], [])


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({}, "body"),
        ({"alias": None}, "body.alias"),
        ({"model_id": None}, "body.model_id"),
        ({"is_archived": None}, "body.is_archived"),
        ({"vin": "corto"}, "body.vin"),
        ({"model_id": "no-existe"}, "body.model_id"),
        ({"alias": "Otro", "workshop_id": "otro"}, "body.workshop_id"),
    ],
)
def test_invalid_change_leaves_the_car_as_it_was(
    lola: TestClient, model: Json, saved: Saved, changes: Json, field: str
) -> None:
    """AC-203, AC-206, AC-207 y AC-208."""
    car = _create(lola, model)
    before = saved()

    _assert_refused(_change(lola, car, **changes), 422, fields=[field])
    assert saved() == before


# --- Eliminar para siempre


def test_archived_car_is_deleted_and_its_vin_is_free(admin: TestClient, model: Json) -> None:
    """AC-012 (VEH-R008): el `admin`, en su propio taller."""
    car, other = _create(admin, model, vin=VIN), _create(admin, model)
    _change(admin, car, is_archived=True)

    deleted = admin.delete(f"{VEHICLES}/{car['id']}")

    assert (deleted.status_code, deleted.content) == (204, b"")
    _assert_refused(admin.get(f"{VEHICLES}/{car['id']}"), 404)
    _assert_refused(admin.delete(f"{VEHICLES}/{car['id']}"), 404)
    assert (_items(admin), _items(admin, archived=True)) == ([other], [])
    assert _create(admin, model, vin=VIN)["vin"] == VIN


def test_car_that_cannot_be_deleted(
    admin: TestClient, lola: TestClient, signed_in: SignIn, model: Json, saved: Saved
) -> None:
    """AC-212: hace falta ser responsable, y que el coche este archivado y sea del taller."""
    owner = signed_in("paco")
    active, archived = _create(lola, model), _create(lola, model)
    _change(lola, archived, is_archived=True)
    before = saved()

    for car in (active, archived, {"id": "no-existe"}):
        assert lola.delete(f"{VEHICLES}/{car['id']}").status_code == 403
    refused = owner.delete(f"{VEHICLES}/{active['id']}")
    _assert_refused(refused, 409)
    assert refused.json()["error"]["message"] == "Archiva el coche antes de eliminarlo"
    foreign, unknown = (admin.delete(f"{VEHICLES}/{id_}") for id_ in (archived["id"], "no-existe"))
    _assert_refused(foreign, 404)
    assert foreign.json() == unknown.json()
    assert saved() == before


# --- Privacidad


def test_car_of_another_workshop_does_not_exist(
    admin: TestClient, lola: TestClient, model: Json, saved: Saved
) -> None:
    """AC-202: en los dos sentidos, y con la misma respuesta que uno inventado."""
    cars = {admin: _create(admin, model), lola: _create(lola, model)}
    before = saved()

    for browser, own in cars.items():
        foreign = next(car for car in cars.values() if car != own)
        assert _items(browser) == _items(browser, model_id=model["id"]) == [own]
        answers = []
        for car in (foreign, {"id": "no-existe"}):
            seen = browser.get(f"{VEHICLES}/{car['id']}")
            _assert_refused(seen, 404)
            changed = _change(browser, car, is_archived=True)
            _assert_refused(changed, 404)
            answers.append((seen.json(), changed.json()))
        assert answers[0] == answers[1]
    assert saved() == before


def test_private_data_never_reaches_the_log(
    app_container: Container,
    lola: TestClient,
    model: Json,
    saved: Saved,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-211: ni al fallar la base de datos."""
    private = {"alias": "El de Lola", "plate": "0000BBB", "vin": VIN, "notes": "Pierde aceite"}
    car = _create(lola, model, **private)
    body = {"model_id": model["id"], **private}
    assert _change(lola, car, **private).status_code == 200
    assert lola.post(VEHICLES, json=body).status_code == 409
    audited = str(saved()["audit_log"])
    with unit_of_work(app_container.session_factory) as session:
        session.execute(sa.text("ALTER TABLE vehicle_unit RENAME COLUMN notes TO other"))
    failed = lola.post(VEHICLES, json=body)

    log = capsys.readouterr().out
    assert failed.status_code == 500
    assert "vehicle_unit" in log
    for text in private.values():
        assert text not in log
        assert text not in audited
        assert text not in failed.text
