"""Buscar clientes del taller. Nombres y telefonos son inventados (TEST-R006)."""

from __future__ import annotations

from collections.abc import Callable

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.container import Container
from app.contexts.identity.domain.account import Account
from app.platform.db import unit_of_work
from app.shared.pagination import Page
from app.shared.search import search_words

SignIn = Callable[..., TestClient]
Saved = Callable[[], dict[str, list[sa.Row]]]

SEARCHES = "/api/v1/customer-searches"
CUSTOMERS = "/api/v1/customers"
PHONE = "+34600000000"


def _create(browser: TestClient, name: str, **data: object) -> None:
    created = browser.post(CUSTOMERS, json={"name": name} | data)
    assert created.status_code == 201


def _found(browser: TestClient, text: str, query: str = "") -> list[object]:
    response = browser.post(SEARCHES + query, json={"text": text})
    assert response.status_code == 200
    return [customer["name"] for customer in response.json()["items"]]


@pytest.mark.parametrize(
    "text",
    ["alvaro", "ÁLVARO nuñ", "600 00 00 00", "+34 600-00.00", "el del bar", "llamar tarde alvaro"],
)
def test_customer_is_found_by_whatever_is_remembered(owner: TestClient, text: str) -> None:
    """AC-009."""
    _create(owner, "Álvaro Núñez, el del bar", phone=PHONE, notes="Llamar\npor la tarde")
    _create(owner, "Bruno")

    assert _found(owner, text) == ["Álvaro Núñez, el del bar"]


def test_found_customer_is_like_any_other(owner: TestClient) -> None:
    _create(owner, "Paco", phone=PHONE)

    found = owner.post(SEARCHES, json={"text": "paco"}).json()

    assert found == owner.get(CUSTOMERS).json()
    assert found["total"] == 1


def test_customers_are_sorted_and_come_in_pages(owner: TestClient) -> None:
    for name in ("Paco Zoe", "paco bruno", "Álvaro Paco", "Paco Ana", "Lola"):
        _create(owner, name)

    page = owner.post(f"{SEARCHES}?limit=2&offset=1", json={"text": "paco"}).json()

    assert _found(owner, "paco") == ["Álvaro Paco", "Paco Ana", "paco bruno", "Paco Zoe"]
    assert [each["name"] for each in page["items"]] == ["Paco Ana", "paco bruno"]
    assert (page["total"], page["limit"], page["offset"]) == (4, 2, 1)


def test_deleted_customer_is_not_found(owner: TestClient) -> None:
    """DATA-R014: no queda ninguna copia para buscar."""
    _create(owner, "Paco")
    customer = owner.get(CUSTOMERS).json()["items"][0]

    assert owner.delete(f"{CUSTOMERS}/{customer['id']}").status_code == 204

    assert _found(owner, "paco") == []


def test_each_workshop_only_finds_its_own(
    owner: TestClient, signed_in: SignIn, container: Container, ana: Account, paco: Account
) -> None:
    """AC-201 y TEST-R010: tampoco el `admin`."""
    admin = signed_in(ana.username)
    _create(owner, "Rosa de Paco", phone=PHONE)
    _create(admin, "Rosa de Ana", phone=PHONE)

    for browser, own in ((owner, "Rosa de Paco"), (admin, "Rosa de Ana")):
        for text in ("rosa", "600000000"):
            found = browser.post(SEARCHES, json={"text": text}).json()
            assert ([each["name"] for each in found["items"]], found["total"]) == ([own], 1)
    with container.customers_reading() as store:
        found = store.customers.search(paco.workshop_id, search_words("ana"), Page())
    assert (found.items, found.total) == ([], 0)


def test_search_without_words_is_rejected(owner: TestClient) -> None:
    """AC-205."""
    rejected = owner.post(SEARCHES, json={"text": "..."})

    assert rejected.status_code == 422
    assert rejected.json()["error"] == {
        "code": "validation_error",
        "message": "Escribe alguna letra o número",
        "details": {"fields": ["body.text"]},
    }


def test_nothing_is_kept_about_a_search(
    app_container: Container,
    owner: TestClient,
    saved: Saved,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-207: ni al fallar la base de datos."""
    _create(owner, "Palabrarara")
    before = saved()

    assert _found(owner, "palabrarara") == ["Palabrarara"]
    assert saved() == before
    with unit_of_work(app_container.session_factory) as session:
        session.execute(sa.text("ALTER TABLE customer RENAME COLUMN notes TO other"))
    failed = owner.post(SEARCHES, json={"text": "palabrarara"})

    log = capsys.readouterr().out
    assert failed.status_code == 500
    assert "/api/v1/customer-searches" in log
    assert "palabrarara" not in (log + failed.text).lower()
