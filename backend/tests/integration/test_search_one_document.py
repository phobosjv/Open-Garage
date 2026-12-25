"""Buscar dentro de un solo documento (AC-116)."""

from __future__ import annotations

import pytest
from documents_support import Json, a_photo, upload, uploaded, url
from fastapi.testclient import TestClient
from identity_support import FakeClock
from ingestion_support import Programs, a_worker, work
from search_support import annotate, new_model, results, shelved, write_pages

from app.config import Settings
from app.container import Container
from app.platform.db import unit_of_work

pytestmark = pytest.mark.usefixtures("no_initial_models")

type Place = tuple[object, object]


@pytest.fixture
def settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"ocr_enabled": True})


def looked_up(browser: TestClient, document: Json, text: str, query: str = "") -> Json:
    response = browser.post(url(document, f"/searches{query}"), json={"text": text})
    assert response.status_code == 200, response.text
    body: Json = response.json()
    return body


def places(browser: TestClient, document: Json, text: str, query: str = "") -> list[Place]:
    items = looked_up(browser, document, text, query)["items"]
    return [(each["source"], each["page"]) for each in items]  # type: ignore[attr-defined]


def test_every_place_comes_out_in_order(
    app_container: Container, owner: TestClient, category: str, clock: FakeClock
) -> None:
    """Con el worker: una de las paginas es una foto, y se lee con OCR."""
    said = "Una {} con letras de sobra para no parecer una foto"
    programs = Programs(app_container)
    pages = [said.format("bobina" if number % 2 else "arandela") for number in range(1, 9)]
    programs.pdf.texts = {b"motor": [*pages, ""]}
    document = uploaded(owner, category, "motor", title="Uno")
    work(a_worker(app_container, clock))
    annotate(owner, document, "Bobina, leido por mi")

    assert places(owner, document, "bobina") == [
        ("annotation", None),
        *(("page", number) for number in (1, 3, 5, 7)),
    ]
    assert places(owner, document, "leido") == [("annotation", None), ("page", 9)]
    [_, scanned] = looked_up(owner, document, "leido")["items"]  # type: ignore[misc]
    marked = [each["text"] for each in scanned["fragments"] if each["is_match"]]
    assert marked == ["Leído"]


def test_note_goes_just_before_its_page(
    app_container: Container, owner: TestClient, category: str, clock: FakeClock
) -> None:
    document = shelved(owner, category, "Uno")
    write_pages(app_container, document, "Bobina", "Bobina, bobina y bobina", "La bobina")
    for text, page in (("Bobina nueva", 2), ("Bobina vieja", 2), ("Otra bobina", None)):
        annotate(owner, document, text, page)
        clock.advance(minutes=1)

    found = looked_up(owner, document, "bobina")["items"]

    said = [
        "".join(each["text"] for each in place["fragments"])  # type: ignore[attr-defined]
        for place in found  # type: ignore[attr-defined]
    ]
    assert said == [
        "Otra bobina",
        "Bobina",
        "Bobina nueva",
        "Bobina vieja",
        "Bobina, bobina y bobina",
        "La bobina",
    ]


def test_total_is_the_one_of_the_general_search(
    app_container: Container, owner: TestClient, category: str
) -> None:
    """Las que ya estan en sus datos no tienen que estar tambien en la pagina."""
    ibiza = new_model(app_container, name="Ibiza")
    document = shelved(owner, category, "Bobina", model_ids=[ibiza.id])
    write_pages(app_container, document, "El par", "Par y culata", "La culata", "Un par, ibiza")

    for text, pages in (
        ("bobina par", [1, 2, 4]),
        ("ibiza culata par", [2]),
        ("bobina ibiza", [4]),
        ("bobina arandela", []),
    ):
        assert places(owner, document, text) == [("page", number) for number in pages]
        total = looked_up(owner, document, text)["total"]
        general = results(owner, text, in_text=True)
        assert total == len(pages) == sum(each["match_count"] for each in general)  # type: ignore[misc]


def test_only_that_document_is_looked_at(
    app_container: Container, owner: TestClient, category: str
) -> None:
    one, other = (shelved(owner, category, title) for title in ("Uno", "Dos"))
    write_pages(app_container, one, "La bobina")
    write_pages(app_container, other, "Portada", "La bobina")
    annotate(owner, other, "Otra bobina", 1)

    assert places(owner, one, "bobina") == [("page", 1)]
    assert places(owner, other, "bobina") == [("annotation", 1), ("page", 2)]


def test_places_come_in_pages(app_container: Container, owner: TestClient, category: str) -> None:
    """API-R004: sin repetir ninguno ni saltarse otro."""
    document = shelved(owner, category, "Uno")
    write_pages(app_container, document, *(f"Bobina {number}" for number in range(1, 61)))
    annotate(owner, document, "Bobina", 30)

    everything = places(owner, document, "bobina", "?limit=100")
    parts = [places(owner, document, "bobina", f"?limit=25&offset={at}") for at in (0, 25, 50)]

    assert len(everything) == 61
    assert everything[28:31] == [("page", 29), ("annotation", 30), ("page", 30)]
    assert [each for part in parts for each in part] == everything
    last = looked_up(owner, document, "bobina", "?limit=25&offset=50")
    assert (last["total"], last["limit"], last["offset"]) == (61, 25, 50)
    assert places(owner, document, "bobina", "?limit=25&offset=75") == []


def test_what_has_no_pages_goes_first_and_says_none(
    app_container: Container, owner: TestClient, category: str
) -> None:
    photo = upload(owner, category, a_photo(), "a.jpg", title="Foto").json()
    write_pages(app_container, photo, "Bobina 0000")
    note = upload(owner, category, b"Un reten", "a.txt", title="Nota").json()
    write_pages(app_container, note, "Un reten", "Otro reten")
    annotate(owner, note, "Este reten no vale", 3)
    annotate(owner, note, "Reten")

    assert places(owner, photo, "bobina") == [("page", None)]
    nowhere = [("annotation", None), ("page", None), ("page", None)]
    assert places(owner, note, "reten") == [*nowhere, ("annotation", 3)]


def test_nothing_is_looked_for_in_the_trash(
    app_container: Container, owner: TestClient, category: str
) -> None:
    """SEA-R009."""
    document = shelved(owner, category, "Uno")
    write_pages(app_container, document, "La bobina")
    assert owner.patch(url(document), json={"is_trashed": True}).status_code == 200

    body = looked_up(owner, document, "bobina")

    assert (body["items"], body["total"]) == ([], 0)


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({}, "body.text"),
        ({"text": None}, "body.text"),
        ({"text": "¿?"}, "body.text"),
        ({"text": "secreto" * 30}, "body.text"),
        ({"text": "1 2 3 4 5 6 7 8 9 10 secreto"}, "body.text"),
        ({"text": "secreto", "in_text": True}, "body.in_text"),
        ({"text": "secreto", "workshop_id": "otro"}, "body.workshop_id"),
    ],
)
def test_search_that_makes_no_sense_is_rejected(
    owner: TestClient, category: str, body: Json, field: str
) -> None:
    document = shelved(owner, category, "Uno")

    rejected = owner.post(url(document, "/searches"), json=body)

    error = rejected.json()["error"]
    assert (rejected.status_code, error["code"]) == (422, "validation_error")
    assert error["details"] == {"fields": [field]}
    assert "secreto" not in rejected.text


def test_nothing_is_kept_about_it(
    app_container: Container,
    owner: TestClient,
    category: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-209 y SEA-R006: tampoco al fallar la base de datos."""
    document = shelved(owner, category, "Uno")
    write_pages(app_container, document, "Una palabrarara")
    assert places(owner, document, "palabrarara") == [("page", 1)]

    with unit_of_work(app_container.session_factory) as session:
        session.connection().exec_driver_sql("DROP TABLE annotation_index")
    failed = owner.post(url(document, "/searches"), json={"text": "palabrarara"})

    log = capsys.readouterr().out
    assert failed.status_code == 500
    assert "/api/v1/documents/{document_id}/searches" in log
    assert "palabrarara" not in (log + failed.text).lower()
