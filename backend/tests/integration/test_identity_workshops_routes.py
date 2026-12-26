"""Administrar los talleres de la instalacion, por HTTP."""

from __future__ import annotations

from collections.abc import Callable

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from httpx import Response
from identity_support import NEW_PASSWORD, PASSWORD

from app.contexts.identity.domain.account import Account
from app.shared.principal import Role

NewBrowser = Callable[[], TestClient]
SignIn = Callable[..., TestClient]
AddAccount = Callable[..., Account]
Saved = Callable[[], dict[str, list[sa.Row]]]

ACCOUNTS = "/api/v1/accounts"
CURRENT = "/api/v1/sessions/current"
WORKSHOPS = "/api/v1/workshops"


def _error(response: Response) -> tuple[int, str, dict[str, object]]:
    error = response.json()["error"]
    return response.status_code, error["code"], error["details"]


def _change(browser: TestClient, workshop_id: str, **changes: object) -> Response:
    return browser.patch(f"{WORKSHOPS}/{workshop_id}", json=changes)


@pytest.fixture
def admin(signed_in: SignIn, ana: Account) -> TestClient:
    return signed_in(ana.username)


# --- Crear


def test_new_workshop_comes_with_its_first_owner(admin: TestClient) -> None:
    """AC-004: la contrasena temporal solo se ve al crearlo."""
    created = admin.post(WORKSHOPS, json={"name": " Taller Sur ", "owner_username": "Paco"})

    answer = created.json()
    workshop, owner = answer["workshop"], answer["owner"]
    password = answer["temporary_password"]
    created_at = "2026-12-22T10:00:00Z"
    assert created.status_code == 201
    assert answer == {
        "workshop": {
            "id": workshop["id"],
            "name": "Taller Sur",
            "is_active": True,
            "created_at": created_at,
        },
        "owner": {
            "id": owner["id"],
            "username": "paco",
            "role": "owner",
            "is_active": True,
            "must_change_password": True,
            "created_at": created_at,
        },
        "temporary_password": password,
        "temporary_password_expires_at": "2026-12-29T10:00:00Z",
    }
    listed = admin.get(WORKSHOPS), admin.get(f"{WORKSHOPS}/{workshop['id']}/owners")
    assert workshop in listed[0].json()["items"]
    assert listed[1].json()["items"] == [owner]
    assert password not in listed[0].text + listed[1].text


def test_first_owner_changes_the_password_before_anything_else(
    admin: TestClient, signed_in: SignIn
) -> None:
    """AC-005: con la temporal solo puede cambiarla. Despues gestiona su taller."""
    body = {"name": "Taller Sur", "owner_username": "paco"}
    created = admin.post(WORKSHOPS, json=body).json()
    temporary = created["temporary_password"]
    paco = signed_in("paco", temporary)

    refused = paco.get(ACCOUNTS)
    change = {"current_password": temporary, "new_password": NEW_PASSWORD}
    changed = paco.put(f"{ACCOUNTS}/me/password", json=change)

    assert _error(refused) == (403, "password_change_required", {})
    assert changed.status_code == 204
    assert paco.get(CURRENT).json()["workshop"]["id"] == created["workshop"]["id"]
    own = paco.get(ACCOUNTS).json()["items"]
    assert own == [created["owner"] | {"must_change_password": False}]


@pytest.mark.usefixtures("paco")
@pytest.mark.parametrize(
    ("body", "status", "field"),
    [
        ({"name": "Taller Sur", "owner_username": "luis"}, 409, "body.name"),
        ({"name": "Taller Este", "owner_username": "PACO"}, 409, "body.owner_username"),
        ({"name": "  ", "owner_username": "luis"}, 422, "body.name"),
        ({"name": "Taller Este", "owner_username": "l"}, 422, "body.owner_username"),
        ({"name": "Taller Este"}, 422, "body.owner_username"),
        ({"name": "Este", "owner_username": "luis", "id": "1"}, 422, "body.id"),
    ],
    ids=["taken_name", "taken_username", "blank_name", "bad_username", "ownerless", "extra"],
)
def test_workshop_is_not_created_if_something_is_wrong(
    admin: TestClient, saved: Saved, body: dict[str, str], status: int, field: str
) -> None:
    """AC-216: ni el taller ni la cuenta."""
    before = saved()

    rejected = admin.post(WORKSHOPS, json=body)

    code = {409: "conflict", 422: "validation_error"}[status]
    assert _error(rejected) == (status, code, {"fields": [field]})
    assert saved() == before


# --- Consultar


def test_workshops_are_given_by_name_and_in_pages(admin: TestClient) -> None:
    for number, name in enumerate(("Zona Motor", "autos Luz")):
        body = {"name": name, "owner_username": f"persona-{number}"}
        assert admin.post(WORKSHOPS, json=body).status_code == 201

    first = admin.get(WORKSHOPS, params={"limit": 2}).json()
    last = admin.get(WORKSHOPS, params={"limit": 2, "offset": 2}).json()

    pages = [[workshop["name"] for workshop in page.pop("items")] for page in (first, last)]
    assert pages == [["autos Luz", "Taller Norte"], ["Zona Motor"]]
    assert first == {"total": 3, "limit": 2, "offset": 0}
    assert last == {"total": 3, "limit": 2, "offset": 2}


def test_one_workshop_is_given_as_in_the_list(admin: TestClient, paco: Account) -> None:
    """AC-302 de `admin`: su nombre y su estado, y nada de lo que guarda."""
    one = admin.get(f"{WORKSHOPS}/{paco.workshop_id}")

    listed = admin.get(WORKSHOPS).json()["items"]
    assert one.status_code == 200
    assert [one.json()] == [each for each in listed if each["id"] == paco.workshop_id]


def test_asking_for_an_unknown_workshop_is_not_found(admin: TestClient) -> None:
    missing = admin.get(f"{WORKSHOPS}/no-existe")

    assert _error(missing) == (404, "not_found", {})
    assert missing.json()["error"]["message"] == "No se encontró el taller"


def test_admin_only_sees_the_owners_of_another_workshop(
    admin: TestClient, add_account: AddAccount, paco: Account
) -> None:
    """AC-209 y WKS-R005: tampoco el total dice cuantas cuentas mas hay."""
    add_account(paco.workshop_id, "lola")
    add_account(paco.workshop_id, "marta", Role.OWNER)
    owners = f"{WORKSHOPS}/{paco.workshop_id}/owners"

    first = admin.get(owners, params={"limit": 1}).json()
    last = admin.get(owners, params={"limit": 1, "offset": 1}).json()

    names = [[account["username"] for account in page.pop("items")] for page in (first, last)]
    assert names == [["marta"], ["paco"]]
    assert (first["total"], last["total"]) == (2, 2)


# --- Renombrar, desactivar y reactivar


def test_deactivated_workshop_is_out_until_it_is_reactivated(
    admin: TestClient,
    signed_in: SignIn,
    new_browser: NewBrowser,
    add_account: AddAccount,
    paco: Account,
) -> None:
    """AC-107. Al reactivarlo, las sesiones de antes siguen cerradas."""
    add_account(paco.workshop_id, "lola")
    phones = [signed_in(username) for username in ("paco", "lola")]
    old_sessions = [{"Cookie": f"session={phone.cookies['session']}"} for phone in phones]
    accounts = phones[0].get(ACCOUNTS).json()

    def enter(username: str) -> int:
        credentials = {"username": username, "password": PASSWORD}
        return new_browser().post("/api/v1/sessions", json=credentials).status_code

    deactivated = _change(admin, paco.workshop_id, is_active=False)

    assert (deactivated.status_code, deactivated.json()["is_active"]) == (200, False)
    assert [phone.get(CURRENT).status_code for phone in phones] == [401, 401]
    assert (enter("paco"), enter("lola")) == (401, 401)
    assert admin.get(CURRENT).status_code == 200

    reactivated = _change(admin, paco.workshop_id, is_active=True)

    assert reactivated.json() == deactivated.json() | {"is_active": True}
    old = [new_browser().get(CURRENT, headers=session).status_code for session in old_sessions]
    assert old == [401, 401]
    assert (enter("paco"), enter("lola")) == (201, 201)
    assert signed_in("paco").get(ACCOUNTS).json() == accounts


def test_renaming_a_workshop_leaves_its_people_inside(
    admin: TestClient, signed_in: SignIn, paco: Account
) -> None:
    phone = signed_in("paco")

    renamed = _change(admin, paco.workshop_id, name=" Taller Nuevo ")

    assert (renamed.status_code, renamed.json()["name"]) == (200, "Taller Nuevo")
    assert renamed.json()["is_active"]
    assert phone.get(CURRENT).json()["workshop"]["name"] == "Taller Nuevo"


def test_workshop_can_be_renamed_and_deactivated_at_once(admin: TestClient, paco: Account) -> None:
    changed = _change(admin, paco.workshop_id, name="Taller Nuevo", is_active=False).json()

    assert (changed["name"], changed["is_active"]) == ("Taller Nuevo", False)
    assert changed in admin.get(WORKSHOPS).json()["items"]


@pytest.mark.parametrize(
    ("changes", "status", "details"),
    [
        ({}, 422, {"fields": ["body"]}),
        ({"name": None}, 422, {"fields": ["body.name"]}),
        ({"is_active": None}, 422, {"fields": ["body.is_active"]}),
        ({"name": None, "is_active": False}, 422, {"fields": ["body.name"]}),
        ({"name": " ", "is_active": False}, 422, {"fields": ["body.name"]}),
        ({"name": "Taller Norte", "is_active": False}, 409, {"fields": ["body.name"]}),
        ({"is_active": False, "id": "1"}, 422, {"fields": ["body.id"]}),
    ],
    ids=["empty", "null_name", "null_active", "null_and_change", "blank_name", "taken", "extra"],
)
def test_invalid_change_leaves_the_workshop_as_it_was(
    admin: TestClient,
    saved: Saved,
    paco: Account,
    changes: dict[str, object],
    status: int,
    details: dict[str, object],
) -> None:
    """AC-215."""
    before = saved()

    rejected = _change(admin, paco.workshop_id, **changes)

    code = {409: "conflict", 422: "validation_error"}[status]
    assert _error(rejected) == (status, code, details)
    assert saved() == before


def test_admin_cannot_deactivate_the_own_workshop(
    admin: TestClient, saved: Saved, ana: Account
) -> None:
    """AC-208."""
    before = saved()

    refused = _change(admin, ana.workshop_id, name="Otro nombre", is_active=False)

    assert _error(refused) == (409, "conflict", {})
    assert refused.json()["error"]["message"] == "No puedes desactivar tu propio taller"
    assert saved() == before


def test_unknown_workshop_is_not_found(admin: TestClient) -> None:
    answers = _change(admin, "no-existe", name="Otro"), admin.get(f"{WORKSHOPS}/no-existe/owners")

    assert [_error(answer) for answer in answers] == [(404, "not_found", {})] * 2
    assert answers[0].json()["error"]["message"] == "No se encontró el taller"


# --- Quien puede


@pytest.mark.parametrize("role", [Role.USER, Role.OWNER])
@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", ""), ("POST", ""), ("GET", "/1"), ("PATCH", "/1"), ("GET", "/1/owners")],
)
def test_only_the_admin_manages_workshops(
    signed_in: SignIn, add_account: AddAccount, paco: Account, role: Role, method: str, path: str
) -> None:
    """AC-203. El rol se mira antes que los datos, que aqui faltan."""
    add_account(paco.workshop_id, "marta", role)

    refused = signed_in("marta").request(method, f"{WORKSHOPS}{path}")

    assert _error(refused) == (403, "permission_denied", {})
