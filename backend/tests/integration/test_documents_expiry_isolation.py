"""Aislamiento de los avisos de lo que caduca entre dos talleres (TEST-R010, AC-221)."""

from __future__ import annotations

from collections.abc import Callable, Collection
from datetime import date, timedelta

import pytest
from documents_support import NOW as STORED
from documents_support import Garage, a_document, add_model, open_garage, save, url
from fastapi.testclient import TestClient
from identity_support import NOW
from search_support import new_car, new_model, shelved

from app.container import Container
from app.contexts.documents.domain.dates import last_noticed_day
from app.contexts.documents.domain.document import Document
from app.contexts.documents.ports.repositories import DocumentsStore
from app.contexts.identity.domain.account import Account
from app.shared.pagination import Page

EXPIRING = "/api/v1/expiring-documents"
TODAY = NOW.date()

pytestmark = pytest.mark.usefixtures("no_initial_models")


def day(offset: int) -> str:
    return (TODAY + timedelta(days=offset)).isoformat()


def expiring(browser: TestClient, **params: object) -> list[object]:
    found = browser.get(EXPIRING, params=params)
    assert found.status_code == 200, found.text
    return [item["document"]["title"] for item in found.json()["items"]]


def test_each_workshop_is_warned_only_of_its_own(
    app_container: Container,
    owner: TestClient,
    signed_in: Callable[..., TestClient],
    paco: Account,
    ana: Account,
    category: str,
) -> None:
    """Ana es `admin`: desde su taller tampoco alcanza lo del otro."""
    admin = signed_in(ana.username)
    model = new_model(app_container)
    his, hers = (
        new_car(app_container, account.workshop_id, model, alias)
        for account, alias in ((paco, "De Paco"), (ana, "De Ana"))
    )
    mine = shelved(owner, category, "Seguro de Paco", expires_on=day(-2), vehicle_ids=[his])
    private = shelved(admin, category, "Seguro de Ana", expires_on=day(-2), vehicle_ids=[hers])
    newer = shelved(admin, category, "Seguro nuevo de Ana", expires_on=day(300))
    assert admin.put(url(newer, "/sharing")).status_code == 204
    assert owner.put(url(newer, f"/vehicles/{his}")).status_code == 204

    assert expiring(owner) == ["Seguro de Paco"]
    assert owner.get(url(mine, "/expiry-notice")).json() == {"notice": "expired"}
    assert expiring(owner, vehicle_id=hers) == []
    assert owner.get(url(private, "/expiry-notice")).status_code == 404

    assert expiring(admin) == ["Seguro de Ana"]
    assert expiring(admin, vehicle_id=his) == []
    assert admin.get(url(mine, "/expiry-notice")).status_code == 404


def _expiring(garage: Garage, category: str, car: str, title: str, offset: int) -> Document:
    expires_on = STORED.date() + timedelta(days=offset)
    return a_document(
        garage, category, title, title=title, expires_on=expires_on, vehicle_ids=[car]
    )


def _titles(
    store: DocumentsStore,
    garage_id: str,
    until: date,
    cars: Collection[str],
    car: str | None = None,
) -> list[str]:
    found = store.documents.list_expiring(garage_id, until, cars, Page(), car)
    return [each.title for each in found.items]


def test_the_repository_never_mixes_workshops(app_container: Container) -> None:
    """Ni pasandole los coches del otro: los activos los da `vehicles`, y aqui no se fia."""
    model = add_model(app_container, "Inventado")
    north, south = (open_garage(app_container, name, model) for name in ("Norte", "Sur"))
    with app_container.taxonomy_reading() as store:
        category = store.categories.list_page(Page(1)).items[0].id
    ours = _expiring(north, category, north.red, "Del norte", -2)
    theirs = _expiring(south, category, south.red, "Del sur", -2)
    newer = _expiring(south, category, south.blue, "Nuevo del sur", 300).shared()
    save(app_container.documents_transaction, ours, theirs, newer)
    until = last_noticed_day(STORED.date())
    north_cars, every_car = (north.red, north.blue), (north.red, north.blue, south.red, south.blue)

    with app_container.documents_transaction() as store:
        # El del sur, que caduca mas tarde, queda en un coche del norte.
        store.documents.link_vehicle(north.id, newer.id, north.red)
        assert _titles(store, north.id, until, north_cars) == ["Del norte"]
        assert _titles(store, north.id, until, every_car) == ["Del norte"]
        assert _titles(store, north.id, until, every_car, south.red) == []
        assert _titles(store, south.id, until, (south.red, south.blue)) == ["Del sur"]
        assert not store.documents.is_covered(north.id, ours, north_cars)
