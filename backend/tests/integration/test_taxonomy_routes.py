"""El arbol de categorias, por HTTP. Salvo que se diga otra cosa, lo cambia un `admin`."""

from __future__ import annotations

from collections.abc import Callable

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from httpx import Response

from app.contexts.identity.domain.account import Account
from app.shared.principal import Role

SignIn = Callable[..., TestClient]
AddAccount = Callable[..., Account]
Saved = Callable[[], dict[str, list[sa.Row]]]
Ids = dict[str, str]

CATEGORIES = "/api/v1/categories"
CODES = {403: "permission_denied", 404: "not_found", 409: "conflict", 422: "validation_error"}


@pytest.fixture
def admin(signed_in: SignIn, ana: Account) -> TestClient:
    return signed_in(ana.username)


@pytest.fixture
def ids(admin: TestClient) -> Ids:
    """Las de partida por su nombre, y una que no existe."""
    return {each["name"]: each["id"] for each in _tree(admin)} | {"nadie": "no-existe"}


def _tree(browser: TestClient) -> list[dict[str, object]]:
    items: list[dict[str, object]] = browser.get(CATEGORIES, params={"limit": 100}).json()["items"]
    return items


def _create(browser: TestClient, name: str, parent_id: str | None = None) -> str:
    created = browser.post(CATEGORIES, json={"name": name, "parent_id": parent_id})
    assert created.status_code == 201
    return str(created.json()["id"])


def _change(browser: TestClient, category_id: str, **changes: object) -> Response:
    return browser.patch(f"{CATEGORIES}/{category_id}", json=changes)


def _assert_refused(response: Response, status: int, *fields: str) -> None:
    error = response.json()["error"]
    details = {"fields": list(fields)} if fields else {}
    assert (response.status_code, error["code"], error["details"]) == (
        status,
        CODES[status],
        details,
    )


# --- Consultar


@pytest.mark.parametrize("role", list(Role))
def test_any_account_sees_the_same_tree(
    admin: TestClient, signed_in: SignIn, add_account: AddAccount, paco: Account, role: Role
) -> None:
    """AC-001 y AC-002: tambien lo que el `admin` acaba de crear, desde otro taller."""
    add_account(paco.workshop_id, "marta", role)
    _create(admin, "Herramientas")

    tree = _tree(signed_in("marta"))

    assert len(tree) == 53
    assert tree == _tree(admin)


def test_tree_is_given_in_pages(admin: TestClient) -> None:
    """AC-109."""
    pages = [
        admin.get(CATEGORIES, params={"limit": 20, "offset": offset}).json()
        for offset in (0, 20, 40)
    ]

    assert [each for page in pages for each in page["items"]] == _tree(admin)
    assert [(page["total"], page["limit"], page["offset"]) for page in pages] == [
        (52, 20, 0),
        (52, 20, 20),
        (52, 20, 40),
    ]


def test_session_is_required(app_container: object, new_browser: Callable[[], TestClient]) -> None:
    assert new_browser().get(CATEGORIES).status_code == 401


# --- Crear


def test_new_subcategory(admin: TestClient, ids: Ids) -> None:
    """AC-002."""
    body = {"name": " Correas  y cadenas ", "parent_id": ids["Distribución"]}

    created = admin.post(CATEGORIES, json=body)

    category = created.json()
    assert created.status_code == 201
    assert category == {
        "id": category["id"],
        "name": "Correas y cadenas",
        "parent_id": ids["Distribución"],
        "is_system": False,
    }
    tree = _tree(admin)
    before = next(each for each in tree if each["id"] == ids["Distribución"])
    assert tree[tree.index(before) + 1] == category


def test_without_a_place_it_is_a_main_one(admin: TestClient) -> None:
    """AC-003."""
    created = admin.post(CATEGORIES, json={"name": "Herramientas"}).json()

    assert (created["parent_id"], created["is_system"]) == (None, False)


@pytest.mark.parametrize(
    ("body", "parent", "status", "field"),
    [
        ({"name": " DISTRIBUCIÓN."}, "Motor", 409, "body.name"),
        ({"name": ""}, "Motor", 422, "body.name"),
        ({"name": "¿?"}, "Motor", 422, "body.name"),
        ({"name": "x" * 61}, "Motor", 422, "body.name"),
        ({"name": None}, "Motor", 422, "body.name"),
        ({}, "Motor", 422, "body.name"),
        ({"name": "Correas"}, "nadie", 422, "body.parent_id"),
        ({"name": "Correas", "is_system": True}, "Motor", 422, "body.is_system"),
    ],
    ids=["taken", "empty", "signs", "long", "null", "nameless", "nowhere", "extra"],
)
def test_category_is_not_created_if_something_is_wrong(
    admin: TestClient,
    ids: Ids,
    saved: Saved,
    body: dict[str, object],
    parent: str,
    status: int,
    field: str,
) -> None:
    """AC-101, AC-204 y AC-205."""
    before = saved()

    refused = admin.post(CATEGORIES, json=body | {"parent_id": ids[parent]})

    _assert_refused(refused, status, field)
    assert "x" * 61 not in refused.text
    assert saved() == before


def test_there_are_three_levels_at_most(admin: TestClient, ids: Ids, saved: Saved) -> None:
    """AC-103."""
    belts = _create(admin, "Correas", ids["Distribución"])
    before = saved()

    deeper = admin.post(CATEGORIES, json={"name": "Dentadas", "parent_id": belts})
    pushed = _change(admin, ids["Distribución"], parent_id=ids["Horquilla"])

    _assert_refused(deeper, 422, "body.parent_id")
    _assert_refused(pushed, 422, "body.parent_id")
    assert saved() == before


# --- Renombrar y mover


def test_system_category_can_be_renamed(admin: TestClient, ids: Ids) -> None:
    """AC-004."""
    renamed = _change(admin, ids["Climatización"], name="Aire y calefacción")

    assert renamed.status_code == 200
    assert renamed.json() == {
        "id": ids["Climatización"],
        "name": "Aire y calefacción",
        "parent_id": None,
        "is_system": True,
    }
    tree = _tree(admin)
    assert tree[0] == renamed.json()
    assert [each["parent_id"] for each in tree[1:3]] == [ids["Climatización"]] * 2


def test_category_moves_with_everything_in_it(admin: TestClient, ids: Ids) -> None:
    """AC-005."""
    belts = _create(admin, "Correas", ids["Distribución"])

    moved = _change(admin, ids["Distribución"], parent_id=ids["Mantenimiento y revisiones"])

    assert moved.json()["parent_id"] == ids["Mantenimiento y revisiones"]
    order = [each["id"] for each in _tree(admin)]
    start = order.index(ids["Mantenimiento y revisiones"])
    assert order[start + 2 : start + 4] == [ids["Distribución"], belts]


def test_null_place_makes_it_a_main_one(admin: TestClient, ids: Ids) -> None:
    """AC-110. Al renombrarla despues, sigue donde esta."""
    moved = _change(admin, ids["Encendido"], parent_id=None).json()
    renamed = _change(admin, ids["Encendido"], name="Bujías").json()

    assert (moved["parent_id"], moved["is_system"]) == (None, False)
    assert renamed == moved | {"name": "Bujías"}


def test_renaming_leaves_it_in_its_place(admin: TestClient, ids: Ids) -> None:
    """AC-101: no choca consigo misma."""
    renamed = _change(admin, ids["Distribución"], name="DISTRIBUCIÓN")

    assert renamed.status_code == 200
    assert renamed.json()["parent_id"] == ids["Motor"]


def test_name_is_checked_where_it_goes(admin: TestClient, ids: Ids) -> None:
    """AC-105."""
    sensors = _create(admin, "Sensores", ids["Motor"])
    _create(admin, "Sensores", ids["Frenos"])

    refused = _change(admin, sensors, parent_id=ids["Frenos"])
    accepted = _change(admin, sensors, parent_id=ids["Frenos"], name="Sensores de motor")

    _assert_refused(refused, 409, "body.parent_id")
    assert accepted.status_code == 200


def test_repeated_change_is_accepted_and_not_recorded(
    admin: TestClient, ids: Ids, saved: Saved
) -> None:
    """AC-106."""
    before = saved()

    repeated = _change(admin, ids["Distribución"], name="Distribución", parent_id=ids["Motor"])

    assert repeated.status_code == 200
    assert saved() == before


@pytest.mark.parametrize(
    ("target", "changes", "status", "fields"),
    [
        ("Lubricación", {"name": "distribucion"}, 409, ["body.name"]),
        ("Lubricación", {"name": "-"}, 422, ["body.name"]),
        ("Lubricación", {}, 422, ["body"]),
        ("Lubricación", {"name": None}, 422, ["body.name"]),
        ("Lubricación", {"name": None, "parent_id": None}, 422, ["body.name"]),
        ("Lubricación", {"parent_id": "no-existe"}, 422, ["body.parent_id"]),
        ("Lubricación", {"name": "Otra", "is_system": True}, 422, ["body.is_system"]),
        ("nadie", {"name": "Otra"}, 404, []),
    ],
    ids=["taken", "signs", "empty", "null", "null_and_move", "nowhere", "extra", "unknown"],
)
def test_invalid_change_leaves_the_tree_as_it_was(
    admin: TestClient,
    ids: Ids,
    saved: Saved,
    target: str,
    changes: dict[str, object],
    status: int,
    fields: list[str],
) -> None:
    """AC-101, AC-204, AC-205 y AC-206."""
    before = saved()

    refused = _change(admin, ids[target], **changes)

    _assert_refused(refused, status, *fields)
    assert saved() == before


def test_category_does_not_go_inside_itself(admin: TestClient, saved: Saved) -> None:
    """AC-104."""
    tools = _create(admin, "Herramientas")
    pullers = _create(admin, "Extractores", tools)
    before = saved()

    for destination in (tools, pullers):
        _assert_refused(_change(admin, tools, parent_id=destination), 422, "body.parent_id")

    assert saved() == before


# --- Borrar


def test_deleted_category_can_be_created_again(admin: TestClient, ids: Ids) -> None:
    """AC-006."""
    path = f"{CATEGORIES}/{ids['Lubricación']}"

    deleted = admin.delete(path)

    assert (deleted.status_code, deleted.content) == (204, b"")
    assert ids["Lubricación"] not in [each["id"] for each in _tree(admin)]
    _assert_refused(admin.delete(path), 404)
    assert _create(admin, "Lubricación", ids["Motor"]) != ids["Lubricación"]


def test_system_categories_are_neither_moved_nor_deleted(
    admin: TestClient, ids: Ids, saved: Saved
) -> None:
    """AC-202: tampoco cuando se queda sin subcategorias."""
    for name in ("Aire acondicionado", "Calefacción y ventilación"):
        assert admin.delete(f"{CATEGORIES}/{ids[name]}").status_code == 204
    before = saved()

    moved = _change(admin, ids["Climatización"], parent_id=ids["Motor"])
    deleted = admin.delete(f"{CATEGORIES}/{ids['Climatización']}")

    _assert_refused(moved, 409, "body.parent_id")
    _assert_refused(deleted, 409)
    assert saved() == before


def test_category_with_subcategories_is_not_deleted(
    admin: TestClient, ids: Ids, saved: Saved
) -> None:
    """AC-203."""
    _create(admin, "Correas", ids["Distribución"])
    before = saved()

    refused = admin.delete(f"{CATEGORIES}/{ids['Distribución']}")

    _assert_refused(refused, 409)
    message = refused.json()["error"]["message"]
    assert message == "Antes de borrarla, mueve o borra sus subcategorías"
    assert saved() == before


# --- Quien puede


@pytest.mark.parametrize("role", [Role.USER, Role.OWNER])
@pytest.mark.parametrize(("method", "path"), [("POST", ""), ("PATCH", "/1"), ("DELETE", "/1")])
def test_only_the_admin_changes_the_tree(
    signed_in: SignIn, add_account: AddAccount, paco: Account, role: Role, method: str, path: str
) -> None:
    """AC-201. El rol se mira antes que los datos, que aqui faltan."""
    add_account(paco.workshop_id, "marta", role)

    _assert_refused(signed_in("marta").request(method, f"{CATEGORIES}{path}"), 403)
