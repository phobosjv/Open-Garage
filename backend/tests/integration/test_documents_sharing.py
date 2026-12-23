"""Compartir documentos con los demas talleres, por HTTP (ADR-0014). Todo es inventado."""

from __future__ import annotations

import io
from collections.abc import Callable
from typing import NamedTuple

import pytest
from documents_support import (
    Garage,
    Json,
    Saved,
    a_pdf,
    a_photo,
    add_model,
    assert_refused,
    listed,
    open_garage,
    upload,
    uploaded,
    url,
)
from fastapi.testclient import TestClient
from httpx import Response
from PIL import Image

from app.container import Container
from app.contexts.identity.domain.account import Account
from app.shared.pagination import Page
from app.shared.principal import Role

pytestmark = pytest.mark.usefixtures("no_initial_models")

SignIn = Callable[..., TestClient]
GPS, ORIENTATION, MAKER = 0x8825, 0x0112, 0x010F
SECRET = "Marca inventada"


class East(NamedTuple):
    """Otro taller, con dos coches."""

    garage: Garage
    owner: TestClient
    user: TestClient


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
def east(app_container: Container, signed_in: SignIn, add_account: Callable[..., Account]) -> East:
    garage = open_garage(app_container, "Este", add_model(app_container, "Inventado"))
    add_account(garage.id, "eva", Role.OWNER)
    add_account(garage.id, "eli")
    return East(garage, signed_in("eva"), signed_in("eli"))


@pytest.fixture
def categories(app_container: Container) -> list[str]:
    with app_container.taxonomy_reading() as store:
        return [each.id for each in store.categories.list_page(Page(2)).items]


@pytest.fixture
def category(categories: list[str]) -> str:
    return categories[0]


def _share(browser: TestClient, document: Json) -> None:
    assert browser.put(url(document, "/sharing")).status_code == 204


def test_shared_document_is_seen_by_everyone(
    owner: TestClient, lola: TestClient, east: East, category: str
) -> None:
    """AC-008: sin decir de quien es, a que coche esta vinculado ni como se llamaba."""
    document = uploaded(east.owner, category, vehicle_ids=[east.garage.red])
    assert_refused(lola.get(url(document)), 404)

    _share(east.owner, document)

    for browser in (owner, lola):
        seen = browser.get(url(document))
        assert seen.json() == document | {
            "vehicle_ids": [],
            "file": {"format": "pdf", "size_bytes": len(a_pdf()), "original_name": None},
            "is_own": False,
            "is_shared": True,
        }
        assert east.garage.id not in seen.text
        assert browser.get(url(document, "/file")).content == a_pdf()
        assert listed(browser) == listed(browser, shared=True) == [document["id"]]
        assert listed(browser, own=True) == []
    assert east.user.get(url(document)).json() == document | {"is_shared": True}


def test_unshared_document_comes_back_with_its_links(
    owner: TestClient, lola: TestClient, east: East, category: str
) -> None:
    """AC-009 (DOC-R010)."""
    document = uploaded(owner, category)
    _share(owner, document)
    link = url(document, f"/vehicles/{east.garage.red}")
    assert east.user.put(link).status_code == 204
    assert east.user.get(url(document)).json()["vehicle_ids"] == [east.garage.red]
    assert lola.get(url(document)).json()["vehicle_ids"] == []

    assert owner.delete(url(document, "/sharing")).status_code == 204

    for path in ("", "/file"):
        assert_refused(east.user.get(url(document, path)), 404)
    assert listed(east.user) == listed(east.user, vehicle_id=east.garage.red) == []
    assert lola.get(url(document)).json() == document

    _share(owner, document)
    assert listed(east.user, vehicle_id=east.garage.red) == [document["id"]]


def test_admin_corrects_what_others_share(
    app_container: Container, admin: TestClient, east: East, categories: list[str]
) -> None:
    """AC-017 (DOC-R011)."""
    model = add_model(app_container, "Otro")
    document = uploaded(east.owner, categories[0], vehicle_ids=[east.garage.red])
    _share(east.owner, document)
    changes = {"title": "Corregido", "category_id": categories[1], "model_ids": [model.id]}

    corrected = admin.patch(url(document), json=changes)

    assert corrected.status_code == 200
    assert corrected.json()["title"] == "Corregido"
    assert corrected.json()["vehicle_ids"] == []
    assert east.user.get(url(document)).json() == document | changes | {"is_shared": True}


def test_same_file_is_shared_only_once(
    owner: TestClient, east: East, saved: Saved, category: str
) -> None:
    """AC-104. Cuando deja de estarlo, ya lo puede compartir el otro."""
    theirs, mine = (uploaded(browser, category) for browser in (east.owner, owner))
    _share(east.owner, theirs)
    before = saved()

    assert_refused(owner.put(url(mine, "/sharing")), 409, existing_id=theirs["id"])

    assert saved() == before
    assert east.owner.delete(url(theirs, "/sharing")).status_code == 204
    _share(owner, mine)


def test_repeating_it_changes_nothing(owner: TestClient, saved: Saved, category: str) -> None:
    """AC-110: ni se anota otra vez."""
    document = uploaded(owner, category)
    assert owner.delete(url(document, "/sharing")).status_code == 204
    assert saved()["audit_log"] == []

    _share(owner, document)
    before = saved()
    _share(owner, document)

    assert saved() == before


def _photo_with_location(image_format: str) -> bytes:
    exif = Image.Exif()
    exif[MAKER], exif[ORIENTATION] = SECRET, 6
    exif.get_ifd(GPS).update({1: "N", 2: (12.0, 34.0, 56.0)})
    return a_photo(image_format, exif=exif)


@pytest.mark.parametrize("image_format", ["JPEG", "PNG", "WEBP"])
def test_photo_reaches_others_without_its_location(
    owner: TestClient, lola: TestClient, east: East, category: str, image_format: str
) -> None:
    """AC-113 (DOC-R016)."""
    photo = _photo_with_location(image_format)
    document = upload(owner, category, photo, "foto", title="Bastidor").json()
    _share(owner, document)

    received = east.user.get(url(document, "/file"))

    theirs, original = (Image.open(io.BytesIO(data)) for data in (received.content, photo))
    assert original.getexif().get_ifd(GPS)
    assert theirs.getexif().get_ifd(GPS) == {}
    assert SECRET.encode() not in received.content
    assert theirs.getexif()[ORIENTATION] == 6
    assert theirs.tobytes() == original.tobytes()
    assert received.headers["Content-Type"] == f"image/{image_format.lower()}"
    assert received.headers["Content-Disposition"].startswith("inline; filename*=utf-8''Bastidor")
    assert received.headers["Content-Security-Policy"] == "default-src 'none'"
    for browser in (owner, lola):
        assert browser.get(url(document, "/file")).content == photo


def test_user_neither_shares_nor_deletes(
    owner: TestClient, lola: TestClient, saved: Saved, category: str
) -> None:
    """AC-201: primero el rol, exista o no el documento."""
    private, shared, trashed = (uploaded(owner, category, text) for text in ("a", "b", "c"))
    _share(owner, shared)
    assert owner.patch(url(trashed), json={"is_trashed": True}).status_code == 200
    before = saved()

    for refused in (
        lola.put(url(private, "/sharing")),
        lola.delete(url(shared, "/sharing")),
        lola.delete(url(trashed)),
        lola.put(url({"id": "inexistente"}, "/sharing")),
        lola.delete(url({"id": "inexistente"}, "/sharing")),
        lola.delete(url({"id": "inexistente"})),
    ):
        assert_refused(refused, 403)

    assert saved() == before


def test_what_others_share_can_only_be_read(
    owner: TestClient, lola: TestClient, admin: TestClient, east: East, saved: Saved, category: str
) -> None:
    """AC-204."""
    document = uploaded(east.owner, category)
    _share(east.owner, document)
    before = saved()

    title, trash = {"title": "Mío"}, {"is_trashed": True}
    for browser, changes in ((owner, title), (lola, title), (owner, trash), (admin, trash)):
        assert_refused(browser.patch(url(document), json=changes), 403)
    assert_refused(admin.patch(url(document), json=title | trash), 403)
    for browser in (owner, admin):
        assert_refused(browser.delete(url(document)), 403)
        assert_refused(browser.put(url(document, "/sharing")), 403)
        assert_refused(browser.delete(url(document, "/sharing")), 403)

    assert saved() == before


def test_steps_cannot_be_skipped(owner: TestClient, saved: Saved, category: str) -> None:
    """AC-211 (DOC-R012)."""
    shared, trashed = (uploaded(owner, category, text) for text in ("a", "b"))
    _share(owner, shared)
    assert owner.patch(url(trashed), json={"is_trashed": True}).status_code == 200
    before = saved()

    trash = owner.patch(url(shared), json={"is_trashed": True})
    assert_refused(trash, 409, fields=["body.is_trashed"])
    assert_refused(owner.delete(url(shared)), 409)
    assert_refused(owner.put(url(trashed, "/sharing")), 409)

    assert saved() == before


# --- Aislamiento


def _attempts(browser: TestClient, document: Json, car: str) -> list[Response]:
    """Todo lo que se puede hacer con un documento."""
    link = url(document, f"/vehicles/{car}")
    return [
        browser.get(url(document)),
        browser.get(url(document, "/file")),
        browser.patch(url(document), json={"title": "Mío"}),
        browser.patch(url(document), json={"is_trashed": False}),
        browser.delete(url(document)),
        browser.put(url(document, "/sharing")),
        browser.delete(url(document, "/sharing")),
        browser.put(link),
        browser.delete(link),
    ]


@pytest.mark.parametrize("is_trashed", [False, True])
def test_workshops_do_not_reach_each_other(
    owner: TestClient,
    admin: TestClient,
    east: East,
    saved: Saved,
    category: str,
    is_trashed: bool,
) -> None:
    """AC-202 (TEST-R010): tampoco el `admin`, y no se nota que existe (WKS-R004)."""
    for number, (browser, other) in enumerate([(east.owner, admin), (admin, owner)]):
        theirs = uploaded(other, category, f"privado {number}")
        changed = other.patch(url(theirs), json={"is_trashed": is_trashed})
        assert changed.status_code == 200
        before = saved()

        answers = _attempts(browser, theirs, east.garage.red)
        missing = _attempts(browser, {"id": "inexistente"}, east.garage.red)

        for answer, same in zip(answers, missing, strict=True):
            assert_refused(answer, 404)
            assert answer.text == same.text
        assert theirs["id"] not in listed(browser) + listed(browser, trashed=True)
        assert saved() == before
