"""Aislamiento de la busqueda entre dos talleres (TEST-R010, SEA-R001 y SEA-R007)."""

from __future__ import annotations

from collections.abc import Callable
from typing import NamedTuple

import pytest
from documents_support import Json, a_pdf, upload, url
from fastapi.testclient import TestClient
from search_support import (
    annotate,
    new_car,
    new_model,
    results,
    searched,
    shelved,
    titles,
    write_pages,
)

from app.container import Container
from app.contexts.documents.ports.search import DocumentQuery, KnownWord
from app.contexts.identity.domain.account import Account
from app.shared.pagination import Page
from app.shared.search import search_words

pytestmark = pytest.mark.usefixtures("no_initial_models")


class Side(NamedTuple):
    browser: TestClient
    account: Account
    private: Json
    shared: Json


@pytest.fixture
def sides(
    app_container: Container,
    signed_in: Callable[..., TestClient],
    category: str,
    paco: Account,
    ana: Account,
) -> list[Side]:
    """Cada taller, con «bobina» en todo lo que tiene. Ana es `admin`."""
    model = new_model(app_container)
    found = []
    for account in (paco, ana):
        browser = signed_in(account.username)
        car = new_car(app_container, account.workshop_id, model, f"Bobina {account.username}")
        documents = []
        for kind in ("privado", "compartido"):
            title = f"{kind} {account.username}"
            document = shelved(browser, category, title, vehicle_ids=[car])
            write_pages(app_container, document, "Una bobina", "Otra bobina")
            annotate(browser, document, "La bobina anotada", 1)
            documents.append(document)
        assert browser.put(url(documents[1], "/sharing")).status_code == 204
        found.append(Side(browser, account, *documents))
    return found


def test_each_workshop_only_finds_what_it_sees(sides: list[Side]) -> None:
    """AC-201: tampoco el `admin`, y tampoco en los totales."""
    for own, other in (sides, sides[::-1]):
        mine, theirs = own.account.username, other.account.username
        both = {f"privado {mine}", f"compartido {mine}"}

        assert set(titles(own.browser, "bobina")) == both
        found = results(own.browser, "bobina", in_text=True)
        counts = {
            each["document"]["title"]: each["match_count"]  # type: ignore[index]
            for each in found
        }
        assert counts == {**dict.fromkeys(both, 3), f"compartido {theirs}": 2}
        assert set(titles(own.browser)) == {*both, f"compartido {theirs}"}
        assert titles(own.browser, "bobina", in_text=True, own=True, shared=True) == [
            f"compartido {mine}"
        ]
        assert titles(own.browser, f"privado {theirs}", in_text=True) == []


def test_total_inside_does_not_count_what_is_not_seen(sides: list[Side]) -> None:
    """AC-201."""
    for own, _ in (sides, sides[::-1]):
        assert searched(own.browser, "otra")["inside_total"] == 3
        assert searched(own.browser, "anotada")["inside_total"] == 2


def test_notes_of_others_are_never_found(sides: list[Side]) -> None:
    """AC-202 y SEA-R007: aunque el documento sea compartido."""
    paco, ana = sides
    annotate(paco.browser, paco.shared, "Una arandela")
    annotate(ana.browser, paco.shared, "Un reten")

    assert titles(paco.browser, "arandela", in_text=True) == ["compartido paco"]
    assert titles(ana.browser, "arandela", in_text=True) == []
    assert titles(ana.browser, "reten", in_text=True) == ["compartido paco"]
    assert titles(paco.browser, "reten", in_text=True) == []


def test_shared_document_does_not_tell_everything(
    app_container: Container, sides: list[Side], category: str
) -> None:
    """AC-202: ni el nombre del fichero ni los coches de su taller."""
    paco, ana = sides
    model = new_model(app_container, name="Panda", engine_code="ZZZ")
    other = new_model(app_container, name="Tipo")
    car = new_car(app_container, paco.account.workshop_id, other, "Furgo")
    data = {"title": "Volante", "model_ids": [model.id], "vehicle_ids": [car]}
    created = upload(paco.browser, category, a_pdf("x"), "factura_lunas.pdf", **data)
    document = created.json()
    write_pages(app_container, document, "Un cojinete")
    assert paco.browser.put(url(document, "/sharing")).status_code == 204

    for text in ("volante", "panda", "zzz", "cojinete"):
        assert titles(ana.browser, text, in_text=True) == ["Volante"]
    for text in ("lunas", "furgo", "tipo"):
        assert titles(ana.browser, text, in_text=True) == []
        assert titles(paco.browser, text) == ["Volante"]
    [found] = results(ana.browser, "volante")
    assert found["document"]["file"]["original_name"] is None  # type: ignore[index]
    assert found["document"]["vehicle_ids"] == []  # type: ignore[index]

    assert paco.browser.delete(url(document, "/sharing")).status_code == 204
    for text in ("volante", "panda", "zzz", "cojinete"):
        assert titles(ana.browser, text, in_text=True) == []


def test_repository_only_finds_what_the_workshop_sees(
    app_container: Container, sides: list[Side]
) -> None:
    """TEST-R010, sin pasar por la sesion."""
    [word] = search_words("bobina")
    query = DocumentQuery(
        words=[KnownWord(word=word, kinds=(), category_ids=(), model_ids=(), vehicle_ids=())],
        in_text=True,
    )
    with app_container.documents_reading() as store:
        for own, other in (sides, sides[::-1]):
            workshop_id = own.account.workshop_id
            found = store.search.find(workshop_id, query, Page())
            ids = {each.document.id for each in found.items}
            assert ids == {own.private["id"], own.shared["id"], other.shared["id"]}
            assert found.total == 3
        nobody = store.search.find("no-existe", query, Page())
        assert {each.document.id for each in nobody.items} == {each.shared["id"] for each in sides}
        everything = [str(each[2 + place]["id"]) for each in sides for place in (0, 1)]
        seen = store.documents.get_many(sides[0].account.workshop_id, everything)
        assert set(seen) == set(everything) - {sides[1].private["id"]}
        names = store.vehicle_names
        for own, other in (sides, sides[::-1]):
            cars = names.units_named(own.account.workshop_id, word)
            assert len(cars) == 1
            assert names.model_of(own.account.workshop_id, cars[0]) is not None
            assert names.model_of(other.account.workshop_id, cars[0]) is None


def test_inside_one_document_each_workshop_only_finds_what_it_sees(sides: list[Side]) -> None:
    """AC-209: lo privado de otro no existe, y de lo compartido no salen sus anotaciones."""
    for own, other in (sides, sides[::-1]):

        def look(document: Json, browser: TestClient = own.browser) -> list[object]:
            found = browser.post(url(document, "/searches"), json={"text": "bobina"}).json()
            assert found["total"] == len(found["items"])
            return [each["source"] for each in found["items"]]

        for document in (own.private, own.shared):
            assert look(document) == ["annotation", "page", "page"]
        assert look(other.shared) == ["page", "page"]

        hidden, missing = (
            own.browser.post(url({"id": each}, "/searches"), json={"text": "bobina"})
            for each in (other.private["id"], "no-existe")
        )
        assert hidden.status_code == missing.status_code == 404
        assert hidden.json() == missing.json()


def test_repository_does_not_look_inside_what_is_not_seen(
    app_container: Container, sides: list[Side]
) -> None:
    """TEST-R010, sin pasar por la sesion."""
    [word] = search_words("bobina")
    words = [KnownWord(word=word, kinds=(), category_ids=(), model_ids=(), vehicle_ids=())]
    with app_container.documents_reading() as store:
        for own, other in (sides, sides[::-1]):
            totals = [
                store.search.find_inside(
                    own.account.workshop_id, str(document["id"]), words, Page()
                ).total
                for document in (own.private, own.shared, other.shared, other.private)
            ]
            assert totals == [3, 3, 2, 0]
