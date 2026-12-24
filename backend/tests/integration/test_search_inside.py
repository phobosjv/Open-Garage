"""Buscar dentro de los documentos y de las anotaciones (SEA-R003 y SEA-R004)."""

from __future__ import annotations

import pytest
from documents_support import a_photo, upload, uploaded, url
from fastapi.testclient import TestClient
from identity_support import FakeClock
from ingestion_support import Programs, a_worker, work
from search_support import (
    annotate,
    inside,
    new_model,
    results,
    searched,
    shelved,
    titles,
    write_pages,
)

from app.config import Settings
from app.container import Container

pytestmark = pytest.mark.usefixtures("no_initial_models")

FILLER = "Una linea cualquiera de relleno. " * 30


@pytest.fixture
def settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"ocr_enabled": True})


def test_page_is_shown_with_its_words_marked(
    app_container: Container, owner: TestClient, category: str
) -> None:
    """AC-003."""
    page = f"{FILLER}El par de apriete de la culata es de 90 Nm.\n{FILLER}"
    document = shelved(owner, category, "Uno")
    write_pages(app_container, document, "Portada", page, "Contraportada")

    [found] = results(owner, "par culatas", in_text=True)

    assert found["match_count"] == 1
    [match] = found["matches"]  # type: ignore[misc]
    assert (match["source"], match["page"]) == ("page", 2)
    marked = [each["text"] for each in match["fragments"] if each["is_match"]]
    assert marked == ["par", "culata"]
    assert "".join(each["text"] for each in match["fragments"]).strip("…") in page


def test_number_of_documents_with_it_inside_is_told(
    app_container: Container, owner: TestClient, category: str
) -> None:
    """AC-004."""
    for title in ("Uno", "Dos"):
        write_pages(app_container, shelved(owner, category, title), "Una bobina")

    body = searched(owner, "bobina")
    assert (body["items"], body["total"], body["inside_total"]) == ([], 0, 2)
    assert searched(owner, "bobina", in_text=True)["inside_total"] is None
    assert searched(owner, "uno")["inside_total"] is None
    assert searched(owner, "nada")["inside_total"] == 0


def test_words_can_be_split_between_page_and_data(
    app_container: Container, owner: TestClient, category: str
) -> None:
    """AC-005."""
    ibiza = new_model(app_container, name="Ibiza")
    pages = ("El par", "El par de la culata", "La culata")
    document = shelved(owner, category, "Uno", model_ids=[ibiza.id])
    write_pages(app_container, document, *pages)
    write_pages(app_container, shelved(owner, category, "Dos"), *pages)

    assert inside(owner, "par culata ibiza") == [("page", 2, ["par", "culata"])]
    assert set(titles(owner, "par culata", in_text=True)) == {"Uno", "Dos"}


def test_each_document_is_looked_at_for_the_words_it_lacks(
    app_container: Container, owner: TestClient, category: str
) -> None:
    """AC-005. A cada uno le faltan otras, y todos se miran a la vez."""
    for title, page in (
        ("Bobina", "El volante"),
        ("Volante", "La bobina"),
        ("Ninguna", "La bobina y el volante"),
        ("Bobina repetida", "La bobina"),
        ("Volante repetido", "El volante"),
        ("Solo una", "La bobina"),
    ):
        write_pages(app_container, shelved(owner, category, title), page)

    found = titles(owner, "bobina volante", in_text=True)

    assert sorted(found, key=str) == ["Bobina", "Ninguna", "Volante"]


def test_words_in_different_pages_are_not_enough(
    app_container: Container, owner: TestClient, category: str
) -> None:
    """AC-106. Tampoco una en una pagina y otra en una anotacion."""
    document = shelved(owner, category, "Uno")
    write_pages(app_container, document, "El par", "La culata")
    annotate(owner, document, "Falta la arandela", 1)

    assert titles(owner, "par culata", in_text=True) == []
    assert titles(owner, "par arandela", in_text=True) == []


def test_annotations_are_searched(owner: TestClient, category: str) -> None:
    """AC-006."""
    document = shelved(owner, category, "Uno")
    note = annotate(owner, document, "Ojo con la arandela", 42)
    assert titles(owner, "arandela") == []
    assert searched(owner, "arandela")["inside_total"] == 1

    assert inside(owner, "arandela") == [("annotation", 42, ["arandela"])]

    of_note = url(document, f"/annotations/{note['id']}")
    assert owner.patch(of_note, json={"text": "Ojo con el retén"}).status_code == 200
    assert titles(owner, "arandela", in_text=True) == []
    assert inside(owner, "reten") == [("annotation", 42, ["retén"])]
    assert owner.delete(of_note).status_code == 204
    assert titles(owner, "reten", in_text=True) == []


def test_order_when_looking_inside(
    app_container: Container, owner: TestClient, category: str, clock: FakeClock
) -> None:
    """AC-104. De lo que solo esta dentro, primero lo que alguien del taller ha anotado.

    Cada documento cuenta por su mejor pagina.
    """
    shelved(owner, category, "Bobina")
    clock.advance(minutes=1)
    shelved(owner, category, "Descripción", description="Con bobina")
    clock.advance(minutes=1)
    annotate(owner, shelved(owner, category, "Anotado"), "La bobina no es esta")
    often = "La bobina, otra bobina y una bobina mas"
    write_pages(app_container, shelved(owner, category, "Muchas"), often, FILLER + "La bobina")
    clock.advance(minutes=1)
    write_pages(app_container, shelved(owner, category, "Una"), "La bobina y otras cosas mas")

    expected = ["Bobina", "Descripción", "Anotado", "Muchas", "Una"]
    assert titles(owner, "bobina", in_text=True) == expected


def test_only_the_three_best_places_are_shown(
    app_container: Container, owner: TestClient, category: str
) -> None:
    """AC-105. La anotacion va delante de las paginas."""
    document = shelved(owner, category, "Uno")
    pages = [f"La bobina {number} y un poco de relleno" for number in range(1, 11)]
    pages[6] = "Bobina, bobina y bobina"
    write_pages(app_container, document, *pages)

    [found] = results(owner, "bobina", in_text=True)
    places = inside(owner, "bobina")
    assert (found["match_count"], len(places)) == (10, 3)
    assert places[0] == ("page", 7, ["Bobina", "bobina", "bobina"])

    annotate(owner, document, "La bobina se cambia entera")
    [found] = results(owner, "bobina", in_text=True)
    places = inside(owner, "bobina")
    assert (found["match_count"], len(places)) == (11, 3)
    assert [each[:2] for each in places[:2]] == [("annotation", None), ("page", 7)]


def test_document_found_by_its_data_also_shows_where(
    app_container: Container, owner: TestClient, category: str
) -> None:
    """Todas estan en los datos: vale cualquier pagina en la que salga alguna."""
    document = shelved(owner, category, "Bobina de encendido")
    write_pages(app_container, document, "Portada", "El encendido", "La bobina")

    [found] = results(owner, "bobina encendido", in_text=True)
    assert found["match_count"] == 2
    write_pages(app_container, document, "Portada")
    [found] = results(owner, "bobina encendido", in_text=True)
    assert (found["match_count"], found["matches"]) == (0, [])


def test_what_has_no_pages_does_not_say_one(
    app_container: Container, owner: TestClient, category: str
) -> None:
    """AC-107. La pagina de una anotacion la pone quien la escribe."""
    photo = upload(owner, category, a_photo(), "a.jpg", title="Foto").json()
    write_pages(app_container, photo, "Bobina 0000")
    assert inside(owner, "bobina") == [("page", None, ["Bobina"])]

    note = upload(owner, category, b"Un reten", "a.txt", title="Nota").json()
    write_pages(app_container, note, "Uno", "Un reten")
    annotate(owner, note, "Este reten no vale", 3)
    assert inside(owner, "reten") == [("annotation", 3, ["reten"]), ("page", None, ["reten"])]


def test_document_is_found_while_it_is_prepared(
    app_container: Container, owner: TestClient, category: str, clock: FakeClock
) -> None:
    """AC-108, con el worker."""
    programs = Programs(app_container)
    programs.pdf.texts = {b"motor": ["Una bobina con letras de sobra", ""]}
    uploaded(owner, category, "motor", title="Uno")
    worker = a_worker(app_container, clock)
    assert titles(owner, "uno", in_text=True) == ["Uno"]
    assert titles(owner, "bobina", in_text=True) == []

    assert worker.run_next()
    assert inside(owner, "bobina") == [("page", 1, ["bobina"])]
    assert titles(owner, "leido", in_text=True) == []

    assert work(worker) == 1
    assert inside(owner, "leido") == [("page", 2, ["Leído"])]


def test_trash_is_never_found(app_container: Container, owner: TestClient, category: str) -> None:
    """AC-109."""
    document = shelved(owner, category, "Uno")
    write_pages(app_container, document, "Una bobina")
    annotate(owner, document, "Una arandela")

    def found() -> list[list[object]]:
        return [titles(owner, text, in_text=True) for text in ("uno", "bobina", "arandela")]

    assert found() == [["Uno"]] * 3

    assert owner.patch(url(document), json={"is_trashed": True}).status_code == 200
    assert found() == [[]] * 3
    assert searched(owner, "bobina")["inside_total"] == 0

    assert owner.patch(url(document), json={"is_trashed": False}).status_code == 200
    assert found() == [["Uno"]] * 3


def test_text_that_looks_like_html_is_only_text(
    app_container: Container, owner: TestClient, category: str
) -> None:
    """AC-115."""
    text = "<script>alert('x')</script> <b>bobina</b> & \x02mas\x03"
    write_pages(app_container, shelved(owner, category, "Uno"), text)

    [found] = results(owner, "bobina", in_text=True)
    [match] = found["matches"]  # type: ignore[misc]
    assert "".join(each["text"] for each in match["fragments"]) == text


def test_huge_page_is_found_but_not_read_whole(
    app_container: Container, owner: TestClient, category: str
) -> None:
    write_pages(app_container, shelved(owner, category, "Uno"), "relleno " * 20_000 + "bobina")

    [found] = results(owner, "bobina", in_text=True)

    [match] = found["matches"]  # type: ignore[misc]
    assert [each["is_match"] for each in match["fragments"]] == [False]
    assert len(match["fragments"][0]["text"]) <= 202
