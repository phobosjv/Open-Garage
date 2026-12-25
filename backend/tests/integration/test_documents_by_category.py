"""Cuantos documentos hay en cada categoria, por HTTP. Todo es inventado (TEST-R006)."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from documents_support import DOCUMENTS, Json, assert_refused, uploaded, url
from fastapi.testclient import TestClient

from app.container import Container
from app.contexts.identity.domain.account import Account
from app.contexts.taxonomy.domain.category import CategoryTree

pytestmark = pytest.mark.usefixtures("no_initial_models")

COUNTS = "/api/v1/category-document-counts"
FILTERS: list[dict[str, bool]] = [
    {},
    {"own": True},
    {"shared": True},
    {"own": True, "shared": True},
]


@pytest.fixture
def ana_browser(signed_in: Callable[..., TestClient], ana: Account) -> TestClient:
    """Responsable de otro taller, y ademas administra la instalacion."""
    return signed_in(ana.username)


@pytest.fixture
def branch(app_container: Container) -> list[str]:
    """Tres niveles: una principal, una suya y otra que cuelga de esa."""
    with app_container.taxonomy_transaction() as store:
        categories = store.categories.list_all()
        child = next(each for each in categories if each.parent_id is not None)
        assert child.parent_id is not None
        grandchild = CategoryTree(categories).create("Inventada", child.id)
        store.categories.add(grandchild)
    return [child.parent_id, child.id, grandchild.id]


@pytest.fixture
def elsewhere(app_container: Container, branch: list[str]) -> str:
    """Otra de las principales."""
    with app_container.taxonomy_reading() as store:
        categories = store.categories.list_all()
    return next(each.id for each in categories if each.parent_id is None and each.id != branch[0])


def counted(browser: TestClient, **filters: object) -> dict[str, int]:
    found = browser.get(COUNTS, params=filters)  # type: ignore[arg-type]
    assert found.status_code == 200, found.text
    items = found.json()["items"]
    assert [each["category_id"] for each in items] == sorted(each["category_id"] for each in items)
    return {each["category_id"]: each["total"] for each in items}


def share(browser: TestClient, document: Json) -> None:
    assert browser.put(url(document, "/sharing")).status_code == 204


def trash(browser: TestClient, document: Json) -> None:
    assert browser.patch(url(document), json={"is_trashed": True}).status_code == 200


def test_each_category_adds_up_what_hangs_from_it(
    owner: TestClient, ana_browser: TestClient, branch: list[str], elsewhere: str
) -> None:
    """AC-119."""
    main, child, grandchild = branch
    for category, content in (
        (main, "uno"),
        (child, "dos"),
        (child, "tres"),
        (grandchild, "cuatro"),
    ):
        uploaded(owner, category, content)
    share(owner, uploaded(owner, child, "propio y compartido"))
    share(ana_browser, uploaded(ana_browser, grandchild, "compartido por otro"))
    trash(owner, uploaded(owner, child, "borrado"))
    trash(owner, uploaded(owner, elsewhere, "borrado y solo"))

    assert counted(owner) == {main: 6, child: 5, grandchild: 2}
    assert counted(owner, own=True) == {main: 5, child: 4, grandchild: 1}
    assert counted(owner, shared=True) == {main: 2, child: 2, grandchild: 1}
    assert counted(owner, own=True, shared=True) == {main: 1, child: 1}


@pytest.mark.parametrize("filters", FILTERS)
def test_number_is_the_total_of_the_list(
    owner: TestClient,
    ana_browser: TestClient,
    branch: list[str],
    elsewhere: str,
    filters: dict[str, bool],
) -> None:
    """AC-119: si no coincidieran, se anunciaria algo que luego no sale."""
    for number, category in enumerate((*branch, elsewhere)):
        uploaded(owner, category, f"privado {number}")
        share(owner, uploaded(owner, category, f"mio {number}"))
        share(ana_browser, uploaded(ana_browser, category, f"suyo {number}"))
        uploaded(ana_browser, category, f"solo suyo {number}")

    counts = counted(owner, **filters)

    assert set(counts) == {*branch, elsewhere}
    for category, total in counts.items():
        listed = owner.get(DOCUMENTS, params={"category_id": category, **filters})
        assert listed.json()["total"] == total


def test_private_documents_of_another_workshop_are_not_noticed(
    owner: TestClient, ana_browser: TestClient, branch: list[str], elsewhere: str
) -> None:
    """AC-218: tampoco los ve quien administra (WKS-R004, WKS-R005)."""
    uploaded(owner, branch[1], "del Sur")
    uploaded(ana_browser, elsewhere, "del Norte")

    for filters in FILTERS:
        assert elsewhere not in counted(owner, **filters)
        assert not set(branch) & set(counted(ana_browser, **filters))
    assert counted(ana_browser) == {elsewhere: 1}


def test_workshop_comes_from_the_session(
    owner: TestClient, ana_browser: TestClient, ana: Account, branch: list[str]
) -> None:
    """WKS-R002."""
    uploaded(ana_browser, branch[0], "del Norte")

    assert counted(owner, workshop_id=ana.workshop_id) == {}


def test_counts_come_in_pages(owner: TestClient, branch: list[str], elsewhere: str) -> None:
    for category, content in ((branch[2], "uno"), (elsewhere, "dos")):
        uploaded(owner, category, content)
    everything = sorted([*branch, elsewhere])

    first, second = (
        owner.get(COUNTS, params={"limit": 3, "offset": offset}).json() for offset in (0, 3)
    )

    assert [each["category_id"] for each in first["items"]] == everything[:3]
    assert [each["category_id"] for each in second["items"]] == everything[3:]
    assert (first["total"], first["limit"], first["offset"]) == (4, 3, 0)
    assert_refused(owner.get(COUNTS, params={"limit": 101}), 422, fields=["query.limit"])


def test_nobody_counts_without_a_session(new_browser: Callable[[], TestClient]) -> None:
    assert new_browser().get(COUNTS).status_code == 401
