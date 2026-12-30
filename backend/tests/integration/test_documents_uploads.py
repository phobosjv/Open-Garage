"""Subir documentos, por HTTP. Todos son inventados y se generan aqui (TEST-R006)."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from documents_support import (
    BOUNDARY,
    DOCUMENTS,
    FORM,
    Json,
    Saved,
    a_pdf,
    a_photo,
    add_model,
    an_office_file,
    assert_refused,
    form_part,
    listed,
    on_disk,
    upload,
    uploaded,
    url,
)
from fastapi.testclient import TestClient
from identity_support import FakeClock
from vehicles_support import a_unit, add

from app.config import Settings
from app.container import Container
from app.contexts.documents.adapters.repositories import SqlDocumentRepository
from app.contexts.identity.domain.account import Account
from app.shared.pagination import Page

pytestmark = pytest.mark.usefixtures("no_initial_models")

SignIn = Callable[..., TestClient]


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
def category(app_container: Container) -> str:
    with app_container.taxonomy_reading() as store:
        return store.categories.list_page(Page(1)).items[0].id


def _end() -> bytes:
    return f"--{BOUNDARY}--\r\n".encode()


# --- Lo que se guarda


@pytest.mark.parametrize("role", ["admin", "owner", "lola"])
def test_any_account_uploads_a_private_document(
    request: pytest.FixtureRequest,
    settings: Settings,
    clock: FakeClock,
    category: str,
    role: str,
) -> None:
    """AC-001. El ultimo sale el primero."""
    browser: TestClient = request.getfixturevalue(role)
    first = uploaded(browser, category, "motor")
    clock.advance(minutes=1)

    created = upload(
        browser, category, a_pdf(), "frenos_v2.pdf", title=" Manual  de frenos ", is_general="true"
    )

    document = created.json()
    assert created.status_code == 201
    assert document == {
        "id": document["id"],
        "title": "Manual de frenos",
        "kind": "manual",
        "category_id": category,
        "description": None,
        "issued_on": None,
        "expires_on": None,
        "is_general": True,
        "brands": [],
        "model_ids": [],
        "vehicle_ids": [],
        "file": {"format": "pdf", "size_bytes": 21, "original_name": "frenos_v2.pdf"},
        "is_own": True,
        "is_shared": False,
        "is_trashed": False,
        "preparation": {
            "state": "pending",
            "reason": None,
            "has_text": False,
            "is_partial": False,
            "has_pdf": False,
        },
        "created_at": "2026-12-22T10:01:00Z",
    }
    assert listed(browser) == [document["id"], first["id"]]
    assert sorted(path.read_bytes() for path in on_disk(settings)) == [a_pdf(), a_pdf("motor")]


def test_complete_document(
    app_container: Container, lola: TestClient, paco: Account, category: str
) -> None:
    """AC-002 y AC-116: el modelo repetido cuenta una vez."""
    models = [add_model(app_container, name) for name in ("Uno", "Dos")]
    cars = [a_unit(paco.workshop_id, model) for model in models]
    add(app_container.vehicles_transaction, *cars)
    model_ids, car_ids = ([each.id for each in items] for items in (models, cars))

    document = uploaded(
        lola,
        category,
        description="Uno\n\ndos",
        model_ids=[*model_ids, model_ids[0]],
        vehicle_ids=car_ids,
    )

    assert document["description"] == "Uno\n\ndos"
    assert document["model_ids"] == sorted(model_ids)
    assert document["vehicle_ids"] == sorted(car_ids)
    assert lola.get(url(document)).json() == document


FORMATS = {
    "pdf": (a_pdf(), "manual.pdf", "pdf"),
    "pdf llamado foto": (a_pdf(), "foto.jpg", "pdf"),
    "jpg": (a_photo(), "foto.jpg", "jpg"),
    "png": (a_photo("PNG"), "foto.png", "png"),
    "webp": (a_photo("WEBP"), "foto.webp", "webp"),
    "txt": (b"90 Nm", "pares.txt", "txt"),
    "docx": (an_office_file("wordprocessingml.document"), "guia.docx", "docx"),
    "xlsx": (an_office_file("spreadsheetml.sheet"), "pares.xlsx", "xlsx"),
}


@pytest.mark.parametrize(("content", "name", "expected"), FORMATS.values(), ids=FORMATS)
def test_every_format_comes_back_as_it_was(
    lola: TestClient, category: str, content: bytes, name: str, expected: str
) -> None:
    """AC-003 y AC-111: el formato sale del contenido."""
    document = upload(lola, category, content, name).json()

    assert document["file"]["format"] == expected
    assert lola.get(url(document, "/file")).content == content


@pytest.mark.parametrize(
    ("text", "encoding", "charset"),
    [("Tensión: 90 Nm", "utf-8", "utf-8"), ("Tensión: 90 Nm", "cp1252", "windows-1252")],
)
def test_old_text_is_read_with_its_accents(
    lola: TestClient, category: str, text: str, encoding: str, charset: str
) -> None:
    """AC-112."""
    document = upload(lola, category, text.encode(encoding), "pares.txt").json()

    file = lola.get(url(document, "/file"))

    assert file.headers["Content-Type"] == f"text/plain; charset={charset}"
    assert file.text == text


@pytest.mark.parametrize(
    ("sent", "shown"),
    [
        ("../../etc/passwd", "passwd"),
        ("C:\\Documentos\\secreto.pdf", "secreto.pdf"),
        ("n" * 3_000 + ".pdf", "n" * 255),
    ],
)
def test_dangerous_name_never_reaches_the_disk(
    lola: TestClient, settings: Settings, category: str, sent: str, shown: str
) -> None:
    """AC-114 (SEC-R008)."""
    document = upload(lola, category, a_pdf(), sent).json()

    [path] = on_disk(settings)
    assert document["file"]["original_name"] == shown
    for piece in ("passwd", "etc", "secreto", "Documentos", "nnn"):
        assert piece not in str(path.relative_to(settings.storage_root))


# --- Ficheros repetidos


def test_repeated_file_points_to_the_one_you_have(
    lola: TestClient, saved: Saved, settings: Settings, category: str
) -> None:
    """AC-101. En la papelera sigue siendo el mismo, y se dice."""
    document = uploaded(lola, category)
    before = saved()
    same = {"fields": ["body.file"], "existing_id": document["id"]}

    repeated = upload(lola, category, a_pdf(), "otro.pdf", title="Otro título")

    assert_refused(repeated, 409, **same)
    assert repeated.json()["error"]["message"] == "Ya tienes ese documento"
    assert saved() == before
    assert len(on_disk(settings)) == 1

    assert lola.patch(url(document), json={"is_trashed": True}).status_code == 200
    repeated = upload(lola, category, a_pdf())
    assert_refused(repeated, 409, **same)
    assert "papelera" in repeated.json()["error"]["message"]


def test_repeated_file_points_to_the_shared_one(
    lola: TestClient, admin: TestClient, settings: Settings, category: str
) -> None:
    """AC-102. Si ademas se tiene uno propio, se senala ese."""
    own, shared = (uploaded(browser, category) for browser in (lola, admin))
    assert admin.put(url(shared, "/sharing")).status_code == 204

    repeated = upload(lola, category, a_pdf())
    assert_refused(repeated, 409, fields=["body.file"], existing_id=own["id"])

    assert lola.patch(url(own), json={"is_trashed": True}).status_code == 200
    other = uploaded(admin, category, "motor")
    assert admin.put(url(other, "/sharing")).status_code == 204
    repeated = upload(lola, category, a_pdf("motor"))
    assert_refused(repeated, 409, fields=["body.file"], existing_id=other["id"])
    assert repeated.json()["error"]["message"] == "Ese documento ya está compartido"
    assert len(on_disk(settings)) == 2


def test_private_file_of_others_is_not_revealed(
    owner: TestClient, admin: TestClient, settings: Settings, category: str
) -> None:
    """AC-103: hay un solo fichero, y se borra cuando ya no lo usa nadie (DOC-R008)."""
    theirs = uploaded(admin, category)

    mine = uploaded(owner, category)

    hidden = {"id": None}
    assert mine | hidden == theirs | hidden
    assert len(on_disk(settings)) == 1

    for browser, document, left in ((admin, theirs, 1), (owner, mine, 0)):
        assert browser.patch(url(document), json={"is_trashed": True}).status_code == 200
        assert owner.get(url(mine, "/file")).content == a_pdf()
        assert browser.delete(url(document)).status_code == 204
        assert len(on_disk(settings)) == left


# --- Lo que no se admite


REJECTED = {
    "programa": (b"MZ\x90\x00" + bytes(600), "manual.pdf"),
    "web": (b"<!doctype html><script>alert(1)</script>", "pagina.html"),
    "svg": (b'<svg xmlns="http://www.w3.org/2000/svg"/>', "esquema.svg"),
    "zip": (an_office_file("otra.cosa"), "manuales.zip"),
    "doc": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(600), "guia.doc"),
    "vacio": (b"", "manual.pdf"),
    "word con macros": (an_office_file("word.document.macroEnabled"), "guia.docx"),
}


@pytest.mark.parametrize(("content", "name"), REJECTED.values(), ids=REJECTED)
def test_other_formats_are_refused(
    lola: TestClient,
    saved: Saved,
    settings: Settings,
    category: str,
    content: bytes,
    name: str,
) -> None:
    """AC-206."""
    before = saved()

    assert_refused(upload(lola, category, content, name), 422, fields=["body.file"])

    assert saved() == before
    assert on_disk(settings) == []


INVALID: list[tuple[Json, str]] = [
    ({"title": None}, "body.title"),
    ({"title": " "}, "body.title"),
    ({"title": "n" * 151}, "body.title"),
    ({"title": ["uno", "dos"]}, "body.title"),
    ({"kind": None}, "body.kind"),
    ({"kind": "novela"}, "body.kind"),
    ({"category_id": None}, "body.category_id"),
    ({"category_id": "inexistente"}, "body.category_id"),
    ({"description": "n" * 2_001}, "body.description"),
    ({"model_ids": "inexistente"}, "body.model_ids"),
    ({"model_ids": [f"modelo-{i}" for i in range(51)]}, "body.model_ids"),
    ({"vehicle_ids": "inexistente"}, "body.vehicle_ids"),
    ({"vehicle_ids": [f"coche-{i}" for i in range(51)]}, "body.vehicle_ids"),
    ({"workshop_id": "otro"}, "body.workshop_id"),
    ({"is_shared": "true"}, "body.is_shared"),
]


@pytest.mark.parametrize(("data", "field"), INVALID)
def test_invalid_data_leaves_nothing_behind(
    lola: TestClient,
    saved: Saved,
    settings: Settings,
    category: str,
    data: Json,
    field: str,
) -> None:
    """AC-203 y AC-207: tampoco el fichero, que se guarda antes que los datos."""
    before = saved()

    assert_refused(upload(lola, category, a_pdf(), **data), 422, fields=[field])

    assert saved() == before
    assert on_disk(settings) == []


def test_car_of_others_is_the_same_as_none(
    app_container: Container, lola: TestClient, ana: Account, category: str
) -> None:
    """AC-205 (WKS-R004)."""
    model = add_model(app_container, "Inventado")
    theirs = a_unit(ana.workshop_id, model)
    add(app_container.vehicles_transaction, theirs)

    answers = {
        upload(lola, category, a_pdf(), vehicle_ids=[car_id]).text for car_id in (theirs.id, "x")
    }

    assert len(answers) == 1
    assert listed(lola) == []


BAD_FORMS = {
    "sin fichero": (form_part("title") + _end(), "body.file"),
    "fichero sin nombre": (form_part("file") + _end(), "body.file"),
    "dos ficheros": (form_part("file", filename="a.pdf") * 2 + _end(), "body"),
    "un campo enorme": (form_part("title", b"n" * 65_537) + _end(), "body"),
    "demasiados campos": (form_part("model_ids") * 201 + _end(), "body"),
    "a medias": (form_part("file", filename="a.pdf"), "body.title"),
    "sin nada": (b"", "body.file"),
}


@pytest.mark.parametrize(("content", "field"), BAD_FORMS.values(), ids=BAD_FORMS)
def test_malformed_form_is_refused(lola: TestClient, content: bytes, field: str) -> None:
    refused = lola.post(DOCUMENTS, content=content, headers=FORM)

    error = refused.json()["error"]
    assert (refused.status_code, error["code"]) == (422, "validation_error")
    assert field in error["details"]["fields"]


@pytest.mark.parametrize("kind", ["application/json", "multipart/form-data", "text/plain"])
def test_only_a_form_is_admitted(lola: TestClient, kind: str) -> None:
    """Tampoco un formulario sin su separador."""
    refused = lola.post(DOCUMENTS, content=b"{}", headers={"Content-Type": kind})

    assert refused.status_code == 422


# --- Cuando algo falla


def test_failed_upload_leaves_no_file(
    lola: TestClient,
    saved: Saved,
    settings: Settings,
    category: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AC-214."""

    def fail(*_: object) -> None:
        raise RuntimeError("fallo simulado")

    before = saved()
    monkeypatch.setattr(SqlDocumentRepository, "add", fail)

    assert upload(lola, category, a_pdf()).status_code == 500

    assert saved() == before
    assert on_disk(settings) == []
