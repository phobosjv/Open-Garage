"""Anotaciones de cada taller, por HTTP (DOC-R006, DOC-R015). Todo es inventado (TEST-R006)."""

from __future__ import annotations

from collections.abc import Callable
from typing import NamedTuple

import pytest
import sqlalchemy as sa
from documents_support import Json, Saved, assert_refused, uploaded, url
from fastapi.testclient import TestClient
from httpx import Response
from identity_support import FakeClock

from app.container import Container
from app.contexts.identity.domain.account import Account
from app.platform.db import unit_of_work
from app.shared.pagination import Page

pytestmark = pytest.mark.usefixtures("no_initial_models")

SignIn = Callable[..., TestClient]


class Staff(NamedTuple):
    """El taller de Paco: el responsable y dos cuentas `user`."""

    paco: TestClient
    lola: TestClient
    luis: TestClient


@pytest.fixture
def staff(signed_in: SignIn, add_account: Callable[..., Account], paco: Account) -> Staff:
    for username in ("lola", "luis"):
        add_account(paco.workshop_id, username)
    return Staff(*(signed_in(username) for username in ("paco", "lola", "luis")))


@pytest.fixture
def admin(signed_in: SignIn, ana: Account) -> TestClient:
    """Responsable de otro taller, y ademas administra la aplicacion."""
    return signed_in(ana.username)


@pytest.fixture
def category(app_container: Container) -> str:
    with app_container.taxonomy_reading() as store:
        return store.categories.list_page(Page(1)).items[0].id


@pytest.fixture
def brakes(staff: Staff, category: str) -> Json:
    """Un documento privado del taller de Paco."""
    return uploaded(staff.lola, category)


def _notes(document: Json, note: Json | None = None) -> str:
    return url(document, "/annotations" + ("" if note is None else f"/{note['id']}"))


def _write(browser: TestClient, document: Json, text: str, **data: object) -> Json:
    created = browser.post(_notes(document), json={"text": text, **data})
    assert created.status_code == 201, created.text
    note: Json = created.json()
    return note


def _texts(browser: TestClient, document: Json, **page: int) -> list[object]:
    found = browser.get(_notes(document), params=page)
    assert found.status_code == 200, found.text
    return [note["text"] for note in found.json()["items"]]


def _share(browser: TestClient, document: Json) -> None:
    assert browser.put(url(document, "/sharing")).status_code == 204


# --- Escribir y leer


def test_everyone_in_the_workshop_reads_what_others_write(
    staff: Staff, clock: FakeClock, brakes: Json
) -> None:
    """AC-012: primero las que no tienen pagina, despues por pagina."""
    far = _write(staff.lola, brakes, "Uno\n\ndos ", page=42)
    clock.advance(minutes=1)
    for author, text, page in (
        (staff.paco, "general", None),
        (staff.luis, "tercera", 3),
        (staff.lola, "otra general", None),
        (staff.paco, "otra de la 3", 3),
    ):
        _write(author, brakes, text, page=page)
        clock.advance(minutes=1)

    assert far == {
        "id": far["id"],
        "page": 42,
        "text": "Uno\n\ndos",
        "author": "lola",
        "is_own": True,
        "created_at": "2026-12-22T10:00:00Z",
        "updated_at": None,
    }
    in_order = ["general", "otra general", "tercera", "otra de la 3", "Uno\n\ndos"]
    for browser in staff:
        assert _texts(browser, brakes) == in_order
    seen = staff.luis.get(_notes(brakes)).json()["items"]
    assert [note["author"] for note in seen] == ["paco", "lola", "luis", "paco", "lola"]
    assert [note["is_own"] for note in seen] == [False, False, True, False, False]


def test_annotations_come_in_pages(staff: Staff, brakes: Json) -> None:
    """Escritas en el mismo instante."""
    for number in range(5):
        _write(staff.lola, brakes, f"nota {number}")

    pages = [_texts(staff.lola, brakes, limit=2, offset=offset) for offset in (0, 2, 4)]

    assert [len(page) for page in pages] == [2, 2, 1]
    assert sorted(str(text) for page in pages for text in page) == [f"nota {n}" for n in range(5)]
    assert staff.lola.get(_notes(brakes), params={"limit": 2}).json()["total"] == 5


def test_name_of_someone_who_left_is_still_shown(
    app_container: Container, staff: Staff, brakes: Json
) -> None:
    _write(staff.luis, brakes, "Ojo con el latiguillo")
    with unit_of_work(app_container.session_factory) as session:
        session.execute(sa.text("UPDATE account SET is_active = 0 WHERE username = 'luis'"))

    [note] = staff.lola.get(_notes(brakes)).json()["items"]

    assert note["author"] == "luis"


# --- Modificar y borrar


def test_own_annotation_is_changed_and_deleted(
    staff: Staff, clock: FakeClock, brakes: Json
) -> None:
    """AC-013."""
    note = _write(staff.lola, brakes, "El par es 90 Nm", page=42)
    clock.advance(hours=1)
    changes = {"text": "El par es 95 Nm", "page": None}

    changed = staff.lola.patch(_notes(brakes, note), json=changes)

    expected = note | changes | {"updated_at": "2026-12-22T11:00:00Z"}
    assert (changed.status_code, changed.json()) == (200, expected)
    clock.advance(hours=1)
    # Lo que no se envia no cambia, y dejarla igual no cuenta como modificarla.
    assert staff.lola.patch(_notes(brakes, note), json={"page": None}).json() == expected
    assert staff.lola.get(_notes(brakes)).json()["items"] == [expected]

    assert staff.lola.delete(_notes(brakes, note)).status_code == 204
    assert _texts(staff.lola, brakes) == []
    assert_refused(staff.lola.delete(_notes(brakes, note)), 404)


def test_owner_deletes_what_others_write(staff: Staff, brakes: Json) -> None:
    """AC-014."""
    note = _write(staff.lola, brakes, "Nota")

    assert staff.paco.delete(_notes(brakes, note)).status_code == 204

    assert _texts(staff.lola, brakes) == []


def test_nobody_rewrites_what_another_person_wrote(
    staff: Staff, saved: Saved, brakes: Json
) -> None:
    """AC-212: ni el responsable."""
    of_lola, of_paco = _write(staff.lola, brakes, "a"), _write(staff.paco, brakes, "b")
    before = saved()

    for browser in (staff.paco, staff.luis):
        assert_refused(browser.patch(_notes(brakes, of_lola), json={"text": "x"}), 403)
    for note in (of_lola, of_paco):
        assert_refused(staff.luis.delete(_notes(brakes, note)), 403)

    assert saved() == before


INVALID: list[tuple[Json, str]] = [
    ({"text": " \n "}, "body.text"),
    ({"text": "n" * 4_001}, "body.text"),
    ({"text": None}, "body.text"),
    ({"page": 0}, "body.page"),
    ({"page": 100_000}, "body.page"),
    ({"page": "última"}, "body.page"),
    ({"workshop_id": "otro"}, "body.workshop_id"),
    ({"author": "paco"}, "body.author"),
]


@pytest.mark.parametrize(("data", "field"), INVALID)
def test_invalid_annotation_is_refused(
    staff: Staff, saved: Saved, brakes: Json, data: Json, field: str
) -> None:
    """AC-203 y AC-213, al escribirla y al modificarla."""
    note = _write(staff.lola, brakes, "Nota")
    before = saved()

    assert_refused(staff.lola.post(_notes(brakes), json={"text": "a"} | data), 422, fields=[field])
    assert_refused(staff.lola.patch(_notes(brakes, note), json=data), 422, fields=[field])

    assert saved() == before


def test_something_has_to_be_sent(staff: Staff, brakes: Json) -> None:
    note = _write(staff.lola, brakes, "Nota")

    assert_refused(staff.lola.post(_notes(brakes), json={}), 422, fields=["body.text"])
    assert_refused(staff.lola.patch(_notes(brakes, note), json={}), 422, fields=["body"])


# --- Documentos compartidos y de otros


def test_each_workshop_sees_only_its_own(staff: Staff, admin: TestClient, brakes: Json) -> None:
    """AC-015: aunque el documento sea el mismo."""
    _share(staff.paco, brakes)
    ours, theirs = _write(staff.lola, brakes, "nuestra"), _write(admin, brakes, "suya")

    assert _texts(staff.paco, brakes) == ["nuestra"]
    assert _texts(admin, brakes) == ["suya"]
    for browser, foreign in ((staff.paco, theirs), (admin, ours)):
        for refused in _attempts(browser, brakes, foreign):
            assert_refused(refused, 404)
    assert _texts(staff.paco, brakes) == ["nuestra"]


def test_annotations_come_back_when_it_is_shared_again(
    staff: Staff, admin: TestClient, saved: Saved, brakes: Json
) -> None:
    """AC-009 (DOC-R010)."""
    _share(staff.paco, brakes)
    note = _write(admin, brakes, "suya")
    assert staff.paco.delete(url(brakes, "/sharing")).status_code == 204
    before = saved()

    reading = admin.get(_notes(brakes))
    writing = admin.post(_notes(brakes), json={"text": "otra"})
    for refused in (reading, writing, *_attempts(admin, brakes, note)):
        assert_refused(refused, 404)

    assert saved() == before
    _share(staff.paco, brakes)
    assert admin.get(_notes(brakes)).json()["items"] == [note]


def test_private_annotations_are_out_of_reach(
    staff: Staff, admin: TestClient, saved: Saved, brakes: Json
) -> None:
    """AC-202 (TEST-R010): igual que un documento que no existe."""
    note = _write(staff.lola, brakes, "privada")
    before = saved()

    def answers(document: Json) -> list[Response]:
        return [
            admin.get(_notes(document)),
            admin.post(_notes(document), json={"text": "a"}),
            *_attempts(admin, document, note),
        ]

    for answer, missing in zip(answers(brakes), answers({"id": "inexistente"}), strict=True):
        assert_refused(answer, 404)
        assert answer.text == missing.text
    assert saved() == before


def test_annotation_belongs_to_its_document(
    staff: Staff, saved: Saved, category: str, brakes: Json
) -> None:
    """La direccion tiene que ser la suya."""
    note = _write(staff.lola, brakes, "Nota")
    other = uploaded(staff.lola, category, "motor")
    before = saved()

    for refused in _attempts(staff.lola, other, note):
        assert_refused(refused, 404)

    assert _texts(staff.lola, other) == []
    assert saved() == before


def test_trash_keeps_the_annotations(staff: Staff, brakes: Json) -> None:
    """AC-010 y AC-011: se pierden solo al eliminar el documento."""
    _write(staff.lola, brakes, "Nota")
    assert staff.lola.patch(url(brakes), json={"is_trashed": True}).status_code == 200
    assert _texts(staff.lola, brakes) == ["Nota"]

    assert staff.paco.delete(url(brakes)).status_code == 204

    assert_refused(staff.lola.get(_notes(brakes)), 404)


def _attempts(browser: TestClient, document: Json, note: Json) -> list[Response]:
    path = _notes(document, note)
    return [browser.patch(path, json={"text": "Mía"}), browser.delete(path)]


# --- Privacidad


def test_annotations_never_reach_the_log(
    app_container: Container,
    staff: Staff,
    saved: Saved,
    brakes: Json,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-215 y AC-216: es el trabajo diario, no se anota en `audit_log`."""
    text = "Texto inventado"
    note = _write(staff.lola, brakes, text)
    refused = staff.lola.post(_notes(brakes), json={"text": text, "page": 0})
    assert refused.status_code == 422
    assert staff.lola.patch(_notes(brakes, note), json={"text": f"{text}."}).status_code == 200
    assert staff.paco.delete(_notes(brakes, note)).status_code == 204
    assert saved()["audit_log"] == []
    with unit_of_work(app_container.session_factory) as session:
        session.execute(sa.text("ALTER TABLE annotation RENAME COLUMN page TO other"))
    failed = staff.lola.post(_notes(brakes), json={"text": text})

    log = capsys.readouterr().out
    assert failed.status_code == 500
    assert "INSERT INTO annotation" in log
    assert text not in log + refused.text + failed.text
