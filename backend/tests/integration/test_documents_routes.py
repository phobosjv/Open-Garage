"""Consultar, corregir y borrar documentos, por HTTP. Todo es inventado (TEST-R006)."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from documents_support import (
    DOCUMENTS,
    Json,
    Saved,
    a_pdf,
    a_photo,
    add_model,
    an_office_file,
    assert_refused,
    listed,
    on_disk,
    upload,
    uploaded,
    url,
)
from fastapi.testclient import TestClient
from httpx import Response
from identity_support import FakeClock
from vehicles_support import a_unit, add

from app.config import Settings
from app.container import Container
from app.contexts.identity.domain.account import Account
from app.contexts.taxonomy.domain.category import Category
from app.shared.pagination import MAX_LIMIT, Page

pytestmark = pytest.mark.usefixtures("no_initial_models")

SignIn = Callable[..., TestClient]
WORD = an_office_file("wordprocessingml.document")


@pytest.fixture
def owner(signed_in: SignIn, paco: Account) -> TestClient:
    return signed_in(paco.username)


@pytest.fixture
def lola(signed_in: SignIn, add_account: Callable[..., Account], paco: Account) -> TestClient:
    """Una cuenta `user` del taller de Paco."""
    add_account(paco.workshop_id, "lola")
    return signed_in("lola")


@pytest.fixture
def admin(signed_in: SignIn, ana: Account) -> TestClient:
    return signed_in(ana.username)


@pytest.fixture
def tree(app_container: Container) -> list[Category]:
    with app_container.taxonomy_reading() as store:
        return list(store.categories.list_page(Page(MAX_LIMIT)).items)


@pytest.fixture
def category(tree: list[Category]) -> str:
    return tree[0].id


@pytest.fixture
def model_id(app_container: Container) -> str:
    return add_model(app_container, "Inventado").id


@pytest.fixture
def cars(app_container: Container, paco: Account, model_id: str) -> list[str]:
    """Tres coches del taller de Paco."""
    with app_container.vehicles_reading() as store:
        model = store.models.get(model_id)
    assert model is not None
    cars = [a_unit(paco.workshop_id, model) for _ in range(3)]
    add(app_container.vehicles_transaction, *cars)
    return [car.id for car in cars]


def _change(browser: TestClient, document: Json, **changes: object) -> Response:
    return browser.patch(url(document), json=changes)


# --- Ver y descargar


@pytest.mark.parametrize(
    ("content", "name", "way", "media_type"),
    [
        (a_pdf(), "a.pdf", "inline", "application/pdf"),
        (a_photo(), "a.jpg", "inline", "image/jpeg"),
        (b"90 Nm", "a.txt", "inline", "text/plain; charset=utf-8"),
        (WORD, "a.docx", "attachment", "application/vnd.openxmlformats-officedocument"),
    ],
)
def test_file_is_available_as_soon_as_it_is_uploaded(
    lola: TestClient, category: str, content: bytes, name: str, way: str, media_type: str
) -> None:
    """AC-004 (DOC-R004)."""
    document = upload(lola, category, content, name, title="Frenos").json()
    extension = document["file"]["format"]

    shown = lola.get(url(document, "/file"))
    downloaded = lola.get(url(document, "/file"), params={"download": True})

    name_sent = f"filename*=utf-8''Frenos.{extension}"
    assert (shown.status_code, shown.content) == (200, content)
    assert shown.headers["Content-Type"].startswith(media_type)
    assert shown.headers["Content-Disposition"] == f"{way}; {name_sent}"
    assert downloaded.headers["Content-Disposition"] == f"attachment; {name_sent}"
    assert downloaded.content == content


def test_part_of_a_file(lola: TestClient, category: str) -> None:
    """AC-005: un visor no tiene que descargar entero un PDF grande."""
    document = uploaded(lola, category)

    part = lola.get(url(document, "/file"), headers={"Range": "bytes=5-9"})

    assert (part.status_code, part.content) == (206, a_pdf()[5:10])
    assert part.headers["Content-Range"] == f"bytes 5-9/{len(a_pdf())}"


def test_title_with_signs_is_a_valid_file_name(lola: TestClient, category: str) -> None:
    """AC-115."""
    document = uploaded(lola, category, title='Frenos 1/2: "señal" ñ')

    sent = lola.get(url(document, "/file")).headers["Content-Disposition"]

    assert sent == "inline; filename*=utf-8''Frenos%201%202%20se%C3%B1al%20%C3%B1.pdf"


def test_nothing_uploaded_is_ever_executed(lola: TestClient, category: str) -> None:
    """AC-217 (SEC-R010)."""
    page = b"<!doctype html><script>alert(1)</script>"
    document = upload(lola, category, page, "pagina.txt").json()

    headers = lola.get(url(document, "/file")).headers

    assert headers["Content-Type"].startswith("text/plain")
    assert headers["Content-Security-Policy"] == "default-src 'none'"
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["Cache-Control"] == "no-store"


def test_missing_file_is_an_error_and_its_data_stay(
    lola: TestClient, settings: Settings, category: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-302."""
    document = uploaded(lola, category)
    [path] = on_disk(settings)
    path.unlink()

    failed = lola.get(url(document, "/file"))

    error = failed.json()["error"]
    assert (failed.status_code, error["code"]) == (500, "internal_error")
    assert error["details"]["request_id"] in capsys.readouterr().out
    assert lola.get(url(document)).json() == document


# --- Listas


def test_category_includes_what_hangs_from_it(
    lola: TestClient, tree: list[Category], category: str
) -> None:
    """AC-107."""
    child = next(each for each in tree if each.parent_id is not None)
    parent = next(each for each in tree if each.id == child.parent_id)
    other = next(each for each in tree if each.parent_id is None and each.id != parent.id)
    inside = {
        uploaded(lola, each.id, content)["id"]
        for each, content in ((parent, "uno"), (child, "dos"))
    }
    outside = uploaded(lola, other.id, "tres")

    assert set(listed(lola, category_id=parent.id)) == inside
    assert listed(lola, category_id=other.id) == [outside["id"]]
    assert listed(lola, category_id="inexistente") == []


def test_filters_are_combined(
    lola: TestClient, admin: TestClient, category: str, model_id: str, cars: list[str]
) -> None:
    """AC-108."""
    full = {"kind": "diagram", "model_ids": [model_id], "vehicle_ids": [cars[0]]}
    both = uploaded(lola, category, "uno", **full)["id"]
    car = uploaded(lola, category, "dos", vehicle_ids=[cars[0]])["id"]
    model = uploaded(lola, category, "tres", kind="diagram", model_ids=[model_id])["id"]
    trashed = uploaded(lola, category, "cuatro", kind="diagram")
    assert _change(lola, trashed, is_trashed=True).status_code == 200
    theirs = uploaded(admin, category, "cinco", kind="diagram", model_ids=[model_id])
    assert admin.put(url(theirs, "/sharing")).status_code == 204
    shared = theirs["id"]

    def found(**filters: object) -> set[object]:
        return set(listed(lola, **filters))

    assert found() == {both, car, model, shared}
    assert found(kind="diagram") == {both, model, shared}
    assert found(vehicle_id=cars[0]) == {both, car}
    assert found(vehicle_id=cars[1]) == set()
    assert found(model_id=model_id, own=True) == {both, model}
    assert found(model_id=model_id, shared=True) == {shared}
    assert found(shared=True, own=True) == set()
    assert found(kind="diagram", model_id=model_id, vehicle_id=cars[0]) == {both}
    assert found(trashed=True) == {trashed["id"]}
    assert found(trashed=True, kind="manual") == set()
    assert_refused(lola.get(DOCUMENTS, params={"kind": "novela"}), 422, fields=["query.kind"])


def test_pages_neither_repeat_nor_skip(lola: TestClient, category: str) -> None:
    """AC-109: subidos en el mismo instante."""
    created = {uploaded(lola, category, str(number))["id"] for number in range(5)}

    pages = [listed(lola, limit=2, offset=offset) for offset in (0, 2, 4)]

    assert [len(page) for page in pages] == [2, 2, 1]
    assert {document for page in pages for document in page} == created
    page = lola.get(DOCUMENTS, params={"limit": 2, "offset": 4}).json()
    assert (page["total"], page["limit"], page["offset"]) == (5, 2, 4)


# --- Corregir y vincular


def test_change_replaces_only_what_is_sent(
    lola: TestClient,
    app_container: Container,
    clock: FakeClock,
    tree: list[Category],
    model_id: str,
    cars: list[str],
) -> None:
    """AC-006."""
    other_model = add_model(app_container, "Otro").id
    document = uploaded(
        lola, tree[0].id, description="Uno", model_ids=[model_id], vehicle_ids=[cars[0]]
    )
    clock.advance(days=1)
    changes = {
        "title": "Esquema",
        "kind": "diagram",
        "category_id": tree[1].id,
        "description": None,
        "model_ids": [other_model],
    }

    changed = _change(lola, document, **changes)

    assert changed.status_code == 200
    assert changed.json() == document | changes
    assert lola.get(url(document)).json() == document | changes
    assert _change(lola, document, model_ids=[]).json()["model_ids"] == []


INVALID: list[tuple[Json, str]] = [
    ({}, "body"),
    ({"title": "!"}, "body.title"),
    ({"title": None}, "body.title"),
    ({"kind": "novela"}, "body.kind"),
    ({"category_id": None}, "body.category_id"),
    ({"category_id": "inexistente"}, "body.category_id"),
    ({"description": "n" * 2_001}, "body.description"),
    # Uno general no lleva modelos: hay que dejar de serlo para probar el que no existe.
    ({"is_general": False, "model_ids": ["inexistente"]}, "body.model_ids"),
    ({"model_ids": None}, "body.model_ids"),
    ({"model_ids": [f"modelo-{i}" for i in range(51)]}, "body.model_ids"),
    ({"is_trashed": None}, "body.is_trashed"),
    ({"is_shared": True}, "body.is_shared"),
    ({"vehicle_ids": []}, "body.vehicle_ids"),
    ({"workshop_id": "otro"}, "body.workshop_id"),
]


@pytest.mark.parametrize(("changes", "field"), INVALID)
def test_invalid_change_is_refused(
    lola: TestClient, saved: Saved, category: str, changes: Json, field: str
) -> None:
    """AC-203 y AC-207."""
    document = uploaded(lola, category)
    before = saved()

    refused = lola.patch(url(document), json=changes)

    assert_refused(refused, 422, fields=[field])
    assert "inexistente" not in refused.text
    assert saved() == before


def test_car_is_linked_and_unlinked(lola: TestClient, category: str, cars: list[str]) -> None:
    """AC-007 y AC-110: repetirlo no cambia nada."""
    document = uploaded(lola, category, vehicle_ids=[cars[1]])
    link = url(document, f"/vehicles/{cars[0]}")

    for action, expected in ((lola.put, sorted(cars[:2])), (lola.delete, [cars[1]])):
        for _ in range(2):
            assert action(link).status_code == 204
            assert lola.get(url(document)).json()["vehicle_ids"] == expected


def test_document_has_room_for_50_cars(
    app_container: Container, lola: TestClient, paco: Account, category: str, model_id: str
) -> None:
    with app_container.vehicles_reading() as store:
        model = store.models.get(model_id)
    assert model is not None
    cars = [a_unit(paco.workshop_id, model) for _ in range(51)]
    add(app_container.vehicles_transaction, *cars)
    document = uploaded(lola, category, vehicle_ids=[car.id for car in cars[:50]])

    refused = lola.put(url(document, f"/vehicles/{cars[50].id}"))

    assert_refused(refused, 422, fields=["path.vehicle_id"])
    assert lola.put(url(document, f"/vehicles/{cars[0].id}")).status_code == 204


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_car_of_others_is_out_of_reach(
    app_container: Container,
    lola: TestClient,
    ana: Account,
    category: str,
    model_id: str,
    method: str,
) -> None:
    """AC-205: igual que uno que no existe."""
    with app_container.vehicles_reading() as store:
        model = store.models.get(model_id)
    assert model is not None
    theirs = a_unit(ana.workshop_id, model)
    add(app_container.vehicles_transaction, theirs)
    document = uploaded(lola, category)

    answers = [
        lola.request(method, url(document, f"/vehicles/{car}")) for car in (theirs.id, "no-existe")
    ]

    assert_refused(answers[0], 404)
    assert answers[0].text == answers[1].text
    assert lola.get(url(document)).json()["vehicle_ids"] == []


# --- Papelera y borrado


def test_trash_keeps_everything(
    lola: TestClient, category: str, model_id: str, cars: list[str]
) -> None:
    """AC-010 y AC-110."""
    document = uploaded(lola, category, model_ids=[model_id], vehicle_ids=cars)

    for _ in range(2):
        assert _change(lola, document, is_trashed=True).json() == document | {"is_trashed": True}
    assert (listed(lola), listed(lola, trashed=True)) == ([], [document["id"]])
    assert lola.get(url(document, "/file")).content == a_pdf()

    assert _change(lola, document, is_trashed=False).json() == document
    assert (listed(lola), listed(lola, trashed=True)) == ([document["id"]], [])


@pytest.mark.parametrize("role", ["owner", "admin"])
def test_deleting_forever(
    request: pytest.FixtureRequest, settings: Settings, category: str, role: str
) -> None:
    """AC-011 y AC-211: antes hay que enviarlo a la papelera."""
    browser: TestClient = request.getfixturevalue(role)
    document = uploaded(browser, category)
    assert_refused(browser.delete(url(document)), 409)
    assert _change(browser, document, is_trashed=True).status_code == 200

    assert browser.delete(url(document)).status_code == 204

    assert on_disk(settings) == []
    for answer in (browser.get(url(document)), browser.delete(url(document))):
        assert_refused(answer, 404)
