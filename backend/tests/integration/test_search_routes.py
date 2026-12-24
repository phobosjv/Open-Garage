"""Los filtros y los limites de la busqueda de documentos, por HTTP."""

from __future__ import annotations

from collections.abc import Callable

import pytest
import sqlalchemy as sa
from documents_support import Json, Saved, url
from fastapi.testclient import TestClient
from search_support import (
    SEARCHES,
    category_named,
    new_car,
    new_model,
    searched,
    shelved,
    titles,
    write_pages,
)

from app.container import Container
from app.contexts.identity.domain.account import Account
from app.platform.db import unit_of_work

pytestmark = pytest.mark.usefixtures("no_initial_models")

SignIn = Callable[..., TestClient]


@pytest.fixture
def library(
    no_initial_models: None,
    app_container: Container,
    owner: TestClient,
    signed_in: SignIn,
    ana: Account,
) -> None:
    """Todos se titulan «Bobina» y algo mas, y lo llevan tambien dentro."""
    old = new_model(app_container, year_from=1985, year_to=1990)
    still_made = new_model(app_container, year_from=2005, year_to=None)
    pads, fork = (
        category_named(app_container, name).id for name in ("Discos y pastillas", "Horquilla")
    )
    admin = signed_in(ana.username)
    for browser, title, category, data in (
        (owner, "vieja", pads, {"kind": "guide", "model_ids": [old.id]}),
        (owner, "nueva", fork, {"kind": "guide", "model_ids": [still_made.id]}),
        (owner, "compartida", pads, {"kind": "parts"}),
        (admin, "ajena", pads, {"kind": "guide", "model_ids": [old.id, still_made.id]}),
        (admin, "privada", pads, {"kind": "guide"}),
    ):
        document = shelved(browser, category, f"Bobina {title}", **data)
        write_pages(app_container, document, "La bobina")
        if title in ("compartida", "ajena"):
            assert browser.put(url(document, "/sharing")).status_code == 204


@pytest.mark.usefixtures("library")
@pytest.mark.parametrize("words", [{}, {"text": "bobina"}, {"text": "bobina", "in_text": True}])
@pytest.mark.parametrize(
    ("filters", "expected"),
    [
        ({}, {"vieja", "nueva", "compartida", "ajena"}),
        ({"category_id": "Frenos"}, {"vieja", "compartida", "ajena"}),
        ({"category_id": "Horquilla"}, {"nueva"}),
        ({"kind": "guide"}, {"vieja", "nueva", "ajena"}),
        ({"own": True}, {"vieja", "nueva", "compartida"}),
        ({"shared": True}, {"compartida", "ajena"}),
        ({"own": True, "shared": True}, {"compartida"}),
        ({"year": 1985}, {"vieja", "ajena"}),
        ({"year": 1990}, {"vieja", "ajena"}),
        ({"year": 1991}, set()),
        ({"year": 2027}, {"nueva", "ajena"}),
        ({"year": 1988, "kind": "guide", "own": True, "category_id": "Frenos"}, {"vieja"}),
    ],
)
def test_filters_can_be_combined(
    app_container: Container,
    owner: TestClient,
    words: Json,
    filters: dict[str, object],
    expected: set[str],
) -> None:
    """AC-010."""
    if "category_id" in filters:
        chosen = category_named(app_container, str(filters["category_id"]))
        filters = {**filters, "category_id": chosen.id}

    found = titles(owner, **{**words, **filters})  # type: ignore[arg-type]

    assert set(found) == {f"Bobina {name}" for name in expected}


@pytest.mark.usefixtures("library")
def test_category_that_does_not_exist_has_nothing(owner: TestClient) -> None:
    assert searched(owner, category_id="no-existe")["total"] == 0


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"text": "¿?"}, "body.text"),
        ({"text": ""}, "body.text"),
        ({"text": "secreto" * 30}, "body.text"),
        ({"text": "1 2 3 4 5 6 7 8 9 10 secreto"}, "body.text"),
        ({"text": "secreto", "vehicle_id": "uno", "model_id": "dos"}, "body.model_id"),
        ({"text": "secreto", "year": 1949}, "body.year"),
        ({"text": "secreto", "year": 2028}, "body.year"),
        ({"text": "secreto", "kind": "novela"}, "body.kind"),
        ({"text": "secreto", "workshop_id": "otro"}, "body.workshop_id"),
        ({"text": "secreto", "trashed": True}, "body.trashed"),
    ],
)
def test_search_that_makes_no_sense_is_rejected(owner: TestClient, body: Json, field: str) -> None:
    """AC-205. Ni el taller ni la papelera se pueden pedir."""
    rejected = owner.post(SEARCHES, json=body)

    error = rejected.json()["error"]
    assert (rejected.status_code, error["code"]) == (422, "validation_error")
    assert error["details"] == {"fields": [field]}
    assert "secreto" not in rejected.text


def test_nothing_is_kept_about_a_search(
    app_container: Container,
    owner: TestClient,
    category: str,
    saved: Saved,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-207: ni al fallar la base de datos."""
    write_pages(app_container, shelved(owner, category, "Uno"), "Una palabrarara")
    before = saved()

    assert titles(owner, "palabrarara", in_text=True) == ["Uno"]
    assert saved() == before
    with unit_of_work(app_container.session_factory) as session:
        session.execute(sa.text("DROP TABLE annotation_index"))
    failed = owner.post(SEARCHES, json={"text": "palabrarara", "in_text": True})

    log = capsys.readouterr().out
    assert failed.status_code == 500
    assert SEARCHES in log
    assert "palabrarara" not in (log + failed.text).lower()


def test_many_words_with_many_documents(
    app_container: Container, owner: TestClient, category: str, paco: Account
) -> None:
    """Cada uno con unas palabras distintas en sus datos y las demas dentro."""
    words = ["uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez"]
    model = new_model(app_container)
    car = new_car(app_container, paco.workshop_id, model, "Rojo")
    for number, word in enumerate(words):
        document = shelved(owner, category, f"Título {word}", vehicle_ids=[car])
        inside = words if number % 2 else [each for each in words if each != word]
        write_pages(app_container, document, " ".join(inside))

    found = searched(owner, " ".join(words), "?limit=3&offset=6", in_text=True, vehicle_id=car)

    assert found["total"] == 10
    assert len(found["items"]) == 3  # type: ignore[arg-type]
