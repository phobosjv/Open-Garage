"""Los clientes de cada taller, por HTTP. Nombres y telefonos son inventados (TEST-R006)."""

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

SignIn = Callable[..., TestClient]
Saved = Callable[[], dict[str, list[sa.Row]]]
Json = dict[str, object]

CUSTOMERS = "/api/v1/customers"
VEHICLES = "/api/v1/vehicles"
CODES = {403: "permission_denied", 404: "not_found", 422: "validation_error"}


@pytest.fixture
def admin(signed_in: SignIn, ana: Account) -> TestClient:
    return signed_in(ana.username)


@pytest.fixture
def owner(signed_in: SignIn, paco: Account) -> TestClient:
    return signed_in(paco.username)


@pytest.fixture
def lola(signed_in: SignIn, add_account: Callable[..., Account], paco: Account) -> TestClient:
    """Una cuenta `user` del taller de Paco."""
    add_account(paco.workshop_id, "lola")
    return signed_in("lola")


@pytest.fixture
def model_id(container: Container) -> str:
    with container.engine.connect() as connection:
        return str(connection.scalar(sa.text("SELECT id FROM vehicle_model LIMIT 1")))


def _create(browser: TestClient, **data: object) -> Json:
    created = browser.post(CUSTOMERS, json={"name": "Paco, el del bar"} | data)
    assert created.status_code == 201
    customer: Json = created.json()
    return customer


def _create_car(browser: TestClient, model_id: str, **data: object) -> Json:
    created = browser.post(VEHICLES, json={"alias": "Ibiza", "model_id": model_id} | data)
    assert created.status_code == 201
    car: Json = created.json()
    return car


def _change(browser: TestClient, item: Json, path: str = CUSTOMERS, **changes: object) -> Response:
    return browser.patch(f"{path}/{item['id']}", json=changes)


def _items(browser: TestClient, path: str = CUSTOMERS, **params: object) -> list[Json]:
    found = browser.get(path, params=params)  # type: ignore[arg-type]
    assert found.status_code == 200
    items: list[Json] = found.json()["items"]
    return items


def _assert_refused(response: Response, status: int, **details: object) -> None:
    error = response.json()["error"]
    expected = (status, CODES[status], details)
    assert (response.status_code, error["code"], error["details"]) == expected


# --- Dar de alta y consultar


@pytest.mark.parametrize("role", ["admin", "owner", "lola"])
def test_any_account_creates_a_customer(request: pytest.FixtureRequest, role: str) -> None:
    """AC-001. No lleva el taller."""
    browser: TestClient = request.getfixturevalue(role)

    customer = _create(browser)

    assert customer == {
        "id": customer["id"],
        "name": "Paco, el del bar",
        "phone": None,
        "notes": None,
        "created_at": "2026-12-22T10:00:00Z",
    }
    assert _items(browser) == [customer]


def test_complete_customer(lola: TestClient) -> None:
    """AC-002."""
    customer = _create(lola, phone="+34 600-00.00 00", notes="Uno\n\ndos")

    assert (customer["phone"], customer["notes"]) == ("+34600000000", "Uno\n\ndos")
    assert lola.get(f"{CUSTOMERS}/{customer['id']}").json() == customer


def test_customers_are_listed_by_name_and_in_pages(lola: TestClient) -> None:
    """AC-004, AC-101 y AC-102."""
    for name in ("bruno", "Zoe", "Álvaro", "Ana", "Ana"):
        _create(lola, name=name)

    assert [each["name"] for each in _items(lola)] == ["Álvaro", "Ana", "Ana", "bruno", "Zoe"]
    page = lola.get(CUSTOMERS, params={"limit": 2, "offset": 2}).json()
    assert [each["name"] for each in page["items"]] == ["Ana", "bruno"]
    assert (page["total"], page["limit"], page["offset"]) == (5, 2, 2)


INVALID = [
    ({"name": " "}, "body.name"),
    ({"name": "¡!"}, "body.name"),
    ({"name": "n" * 81}, "body.name"),
    ({"name": None}, "body.name"),
    ({"phone": "60000"}, "body.phone"),
    ({"phone": "600000abc"}, "body.phone"),
    ({"notes": "n" * 2_001}, "body.notes"),
    ({"workshop_id": "otro"}, "body.workshop_id"),
    ({"email": "inventado"}, "body.email"),
]


@pytest.mark.parametrize(("data", "field"), INVALID)
def test_invalid_customer_is_not_created(
    lola: TestClient, saved: Saved, data: Json, field: str
) -> None:
    """AC-203 y AC-205. Tampoco admite otros campos (CUS-R001)."""
    before = saved()

    refused = lola.post(CUSTOMERS, json={"name": "Paco"} | data)

    _assert_refused(refused, 422, fields=[field])
    assert "600000abc" not in refused.text
    assert "n" * 81 not in refused.text
    assert saved() == before


# --- Modificar


def test_change_leaves_the_rest_as_it_was(lola: TestClient) -> None:
    """AC-003 y AC-103."""
    customer = _create(lola, phone="600000000", notes="Uno")

    changed = _change(lola, customer, notes="Dos", phone=None)

    assert changed.status_code == 200
    assert changed.json() == customer | {"notes": "Dos", "phone": None}
    assert _change(lola, customer, notes="Dos").json() == changed.json()
    assert _items(lola) == [changed.json()]


@pytest.mark.parametrize(("changes", "field"), [({}, "body"), *INVALID])
def test_invalid_change_leaves_the_customer_as_it_was(
    lola: TestClient, saved: Saved, changes: Json, field: str
) -> None:
    """AC-203, AC-205 y AC-207."""
    customer = _create(lola, phone="600000000")
    before = saved()

    _assert_refused(_change(lola, customer, **changes), 422, fields=[field])
    assert saved() == before


# --- Los coches de un cliente


def test_car_is_given_to_a_customer(lola: TestClient, model_id: str) -> None:
    """AC-005 y AC-006."""
    paco, ana = _create(lola), _create(lola, name="Ana")
    new = _create_car(lola, model_id, alias="Nuevo", customer_id=paco["id"])
    old, free = (_create_car(lola, model_id, alias=alias) for alias in ("Antes", "Libre"))
    assert (new["customer_id"], old["customer_id"]) == (paco["id"], None)

    changed = _change(lola, old, VEHICLES, customer_id=paco["id"])

    assert changed.json() == old | {"customer_id": paco["id"]}
    assert _items(lola, VEHICLES, customer_id=paco["id"]) == [changed.json(), new]
    assert _items(lola, VEHICLES, customer_id=ana["id"]) == []
    assert len(_items(lola, VEHICLES)) == 3

    assert _change(lola, old, VEHICLES, customer_id=ana["id"]).json()["customer_id"] == ana["id"]
    assert _change(lola, old, VEHICLES, customer_id=None).json() == old
    assert lola.get(f"{VEHICLES}/{free['id']}").json() == free


def test_archived_car_keeps_its_customer(lola: TestClient, model_id: str) -> None:
    """AC-104."""
    paco, ana = _create(lola), _create(lola, name="Ana")
    car = _create_car(lola, model_id, customer_id=paco["id"])

    archived = _change(lola, car, VEHICLES, is_archived=True).json()

    assert archived == car | {"is_archived": True}
    assert _items(lola, VEHICLES, customer_id=paco["id"], archived=True) == [archived]
    moved = _change(lola, car, VEHICLES, customer_id=ana["id"]).json()
    assert moved == archived | {"customer_id": ana["id"]}
    recovered = _change(lola, car, VEHICLES, is_archived=False).json()
    assert recovered == car | {"customer_id": ana["id"]}


def test_customer_of_another_workshop_cannot_be_given_a_car(
    admin: TestClient, lola: TestClient, model_id: str, saved: Saved
) -> None:
    """AC-204: la misma respuesta que con uno inventado."""
    foreign, car = _create(admin), _create_car(lola, model_id)
    before = saved()

    answers = []
    for customer_id in (foreign["id"], "no-existe"):
        body = {"alias": "Otro", "model_id": model_id, "customer_id": customer_id}
        created = lola.post(VEHICLES, json=body)
        changed = _change(lola, car, VEHICLES, customer_id=customer_id)
        for refused in (created, changed):
            _assert_refused(refused, 422, fields=["body.customer_id"])
            assert refused.json()["error"]["message"] == "El cliente elegido no existe"
        answers.append((created.json(), changed.json()))
        assert _items(lola, VEHICLES, customer_id=customer_id) == []
    assert answers[0] == answers[1]
    assert saved() == before


# --- Borrar


def test_deleted_customer_leaves_the_cars_in_the_workshop(owner: TestClient, model_id: str) -> None:
    """AC-007."""
    paco, ana = _create(owner), _create(owner, name="Ana")
    data = {"customer_id": paco["id"], "plate": "0000BBB", "vin": VIN, "notes": "Uno\ndos"}
    active = _create_car(owner, model_id, **data)
    archived = _create_car(owner, model_id, customer_id=paco["id"])
    archived = _change(owner, archived, VEHICLES, is_archived=True).json()
    unrelated = _create_car(owner, model_id, alias="Otro", customer_id=ana["id"])

    deleted = owner.delete(f"{CUSTOMERS}/{paco['id']}")

    assert (deleted.status_code, deleted.content) == (204, b"")
    assert _items(owner) == [ana]
    assert _items(owner, VEHICLES) == [active | {"customer_id": None}, unrelated]
    assert _items(owner, VEHICLES, archived=True) == [archived | {"customer_id": None}]


@pytest.mark.parametrize("role", ["admin", "owner"])
def test_deleted_customer_is_gone(request: pytest.FixtureRequest, role: str) -> None:
    """AC-008, AC-105 y AC-206."""
    browser: TestClient = request.getfixturevalue(role)
    customer = _create(browser)
    path = f"{CUSTOMERS}/{customer['id']}"

    assert browser.delete(path).status_code == 204

    for response in (browser.get(path), browser.patch(path, json={"name": "Ana"})):
        _assert_refused(response, 404)
    _assert_refused(browser.delete(path), 404)


def test_user_cannot_delete_a_customer(lola: TestClient, saved: Saved) -> None:
    """AC-201: ni el que ha creado, ni saber si existe."""
    customer = _create(lola)
    before = saved()

    for customer_id in (customer["id"], "no-existe"):
        _assert_refused(lola.delete(f"{CUSTOMERS}/{customer_id}"), 403)
    assert saved() == before


# --- Privacidad


def test_customer_of_another_workshop_does_not_exist(
    admin: TestClient, owner: TestClient, model_id: str, saved: Saved
) -> None:
    """AC-202: en los dos sentidos, y con la misma respuesta que uno inventado."""
    customers = {admin: _create(admin), owner: _create(owner)}
    for browser, own in customers.items():
        _create_car(browser, model_id, customer_id=own["id"])
    before = saved()

    for browser, own in customers.items():
        foreign = next(each for each in customers.values() if each != own)
        assert _items(browser) == [own]
        answers = []
        for customer in (foreign, {"id": "no-existe"}):
            path = f"{CUSTOMERS}/{customer['id']}"
            responses = [
                browser.get(path),
                _change(browser, customer, name="Mio"),
                browser.delete(path),
            ]
            for response in responses:
                _assert_refused(response, 404)
            answers.append([response.json() for response in responses])
        assert answers[0] == answers[1]
    assert saved() == before


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", CUSTOMERS),
        ("POST", CUSTOMERS),
        ("GET", f"{CUSTOMERS}/uno"),
        ("PATCH", f"{CUSTOMERS}/uno"),
        ("DELETE", f"{CUSTOMERS}/uno"),
        ("DELETE", f"{VEHICLES}/uno"),
    ],
)
def test_session_is_required(new_browser: Callable[[], TestClient], method: str, path: str) -> None:
    body = {"name": "Paco"} if method in ("POST", "PATCH") else None

    assert new_browser().request(method, path, json=body).status_code == 401


def test_private_data_never_reaches_the_log(
    app_container: Container,
    owner: TestClient,
    saved: Saved,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-210: ni al fallar la base de datos."""
    private = {"name": "Nombre Inventado", "phone": "+34600000123", "notes": "Nota inventada"}
    customer = _create(owner, **private)
    assert _change(owner, customer, **private).status_code == 200
    refused = owner.post(CUSTOMERS, json=private | {"phone": "600000123x"})
    assert refused.status_code == 422
    assert owner.delete(f"{CUSTOMERS}/{customer['id']}").status_code == 204
    audited = str(saved()["audit_log"])
    with unit_of_work(app_container.session_factory) as session:
        session.execute(sa.text("ALTER TABLE customer RENAME COLUMN notes TO other"))
    failed = owner.post(CUSTOMERS, json=private)

    log = capsys.readouterr().out
    assert failed.status_code == 500
    assert "INSERT INTO customer" in log
    for text in (*private.values(), "600000123", "nombre inventado"):
        assert text not in log
        assert text not in audited
        assert text not in refused.text + failed.text
