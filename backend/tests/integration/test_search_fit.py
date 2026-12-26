"""Que documentos sirven para un coche (SEA-R008). Todo es inventado (TEST-R006)."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from documents_support import url
from fastapi.testclient import TestClient
from identity_support import FakeClock
from search_support import (
    annotate,
    fits,
    new_car,
    new_model,
    searched,
    shelved,
    titles,
    write_pages,
)

from app.container import Container
from app.contexts.identity.domain.account import Account
from app.contexts.vehicles.domain.vehicle_model import VehicleKind, VehicleModel

pytestmark = pytest.mark.usefixtures("no_initial_models")

SignIn = Callable[..., TestClient]


@pytest.fixture
def model(app_container: Container) -> VehicleModel:
    """De 1999 a 2002."""
    return new_model(app_container)


@pytest.fixture
def car(app_container: Container, paco: Account, model: VehicleModel) -> str:
    return new_car(app_container, paco.workshop_id, model, "Rojo")


def test_what_fits_a_car_goes_in_order_and_with_its_reason(
    app_container: Container,
    owner: TestClient,
    category: str,
    model: VehicleModel,
    car: str,
    paco: Account,
) -> None:
    """AC-007."""
    other_engine = new_model(app_container, power_cv=110)
    another = new_model(app_container, name="León")
    same_model = new_car(app_container, paco.workshop_id, model, "Azul")
    shelved(owner, category, "Del coche", vehicle_ids=[car])
    shelved(owner, category, "Del modelo", model_ids=[model.id])
    shelved(owner, category, "Otro motor", model_ids=[other_engine.id])
    shelved(owner, category, "General")
    shelved(owner, category, "Otro modelo", model_ids=[another.id])
    shelved(owner, category, "De otro coche igual", vehicle_ids=[same_model])

    rest = [("Del modelo", "model"), ("Otro motor", "other_engine"), ("General", "general")]
    assert fits(owner, vehicle_id=car) == [("Del coche", "vehicle"), *rest]
    assert fits(owner, model_id=model.id) == rest
    assert fits(owner, "otro", vehicle_id=car) == [("Otro motor", "other_engine")]


def test_model_also_finds_what_is_of_one_of_its_cars(
    owner: TestClient, category: str, model: VehicleModel, car: str
) -> None:
    """AC-007: si tambien es del modelo."""
    shelved(owner, category, "De los dos", vehicle_ids=[car], model_ids=[model.id])

    assert fits(owner, model_id=model.id) == [("De los dos", "model")]


def test_document_comes_out_once_with_its_best_reason(
    app_container: Container, owner: TestClient, category: str, model: VehicleModel, car: str
) -> None:
    """AC-112."""
    other_engine = new_model(app_container, power_cv=110)
    models = [model.id, other_engine.id]
    shelved(owner, category, "Todo", vehicle_ids=[car], model_ids=models)

    assert fits(owner, vehicle_id=car) == [("Todo", "vehicle")]


@pytest.mark.parametrize(
    ("changes", "fits_too"),
    [
        ({"year_from": 2002, "year_to": 2008}, True),
        ({"year_from": 1990, "year_to": 1999}, True),
        ({"year_from": 1990, "year_to": None}, True),
        ({"brand": "Seat", "name": "IBIZA", "power_cv": 110}, True),
        ({"year_from": 2003, "year_to": 2008}, False),
        ({"year_from": 1990, "year_to": 1998}, False),
        ({"year_from": 2003, "year_to": None}, False),
        ({"kind": VehicleKind.VAN, "power_cv": 110}, False),
        ({"brand": "Fiat"}, False),
        ({"name": "Ibiza ST"}, False),
    ],
)
def test_other_engine_is_the_same_car_in_the_same_years(
    app_container: Container,
    owner: TestClient,
    category: str,
    model: VehicleModel,
    changes: dict[str, object],
    fits_too: bool,
) -> None:
    """AC-113: otra generacion con el mismo nombre no sirve."""
    other = new_model(app_container, **changes)
    shelved(owner, category, "Uno", model_ids=[other.id])

    expected = [("Uno", "other_engine")] if fits_too else []
    assert fits(owner, model_id=model.id) == expected
    if fits_too:
        shelved(owner, category, "Dos", model_ids=[model.id])
        assert ("Dos", "other_engine") in fits(owner, model_id=other.id)


def test_reason_goes_before_everything_else(
    app_container: Container,
    owner: TestClient,
    category: str,
    model: VehicleModel,
    car: str,
    clock: FakeClock,
) -> None:
    """Dentro de cada motivo, el orden de siempre."""
    inside = shelved(owner, category, "Dentro", vehicle_ids=[car])
    write_pages(app_container, inside, "Una bobina")
    for title, description, links in (
        ("Bobina general", None, []),
        ("Datos", "La bobina", [model.id]),
        ("Bobina del modelo", None, [model.id]),
        ("Datos general", "La bobina", []),
    ):
        clock.advance(minutes=1)
        shelved(owner, category, title, description=description, model_ids=links)

    found = titles(owner, "bobina", vehicle_id=car, in_text=True)

    general = ["Bobina general", "Datos general"]
    assert found == ["Dentro", "Bobina del modelo", "Datos", *general]
    assert titles(owner, "bobina", vehicle_id=car) == found[1:]


def test_inside_total_only_counts_what_fits(
    app_container: Container, owner: TestClient, category: str, car: str
) -> None:
    other = new_model(app_container, name="León")
    for title, links in (("Uno", []), ("Dos", [other.id])):
        document = shelved(owner, category, title, model_ids=links)
        write_pages(app_container, document, "Una bobina")
        annotate(owner, document, "Una bobina")

    assert searched(owner, "bobina", vehicle_id=car)["inside_total"] == 1


def test_cars_of_others_are_not_mentioned(
    app_container: Container,
    owner: TestClient,
    signed_in: SignIn,
    category: str,
    model: VehicleModel,
    car: str,
    ana: Account,
) -> None:
    """AC-203: a quien no ve esos vinculos no le sale, como uno sin nada (DOC-R002)."""
    document = shelved(owner, category, "Uno", vehicle_ids=[car])
    assert owner.put(url(document, "/sharing")).status_code == 204
    car_of_ana = new_car(app_container, ana.workshop_id, model, "Verde")
    admin = signed_in(ana.username)

    assert fits(admin, vehicle_id=car_of_ana) == []
    assert titles(admin, "uno") == ["Uno"]
    assert admin.put(url(document, f"/vehicles/{car_of_ana}")).status_code == 204
    assert fits(admin, vehicle_id=car_of_ana) == [("Uno", "vehicle")]
    assert fits(owner, vehicle_id=car) == [("Uno", "vehicle")]


@pytest.mark.parametrize("terms", [{}, {"text": "uno"}, {"text": "uno", "in_text": True}])
def test_car_of_another_workshop_is_like_none(
    app_container: Container,
    owner: TestClient,
    category: str,
    model: VehicleModel,
    ana: Account,
    terms: dict[str, object],
) -> None:
    """AC-204: ni siquiera sale lo general, que diria que ese coche si existe."""
    shelved(owner, category, "Uno")
    car_of_ana = new_car(app_container, ana.workshop_id, model, "Verde")

    answers = [
        searched(owner, **terms, **chosen)
        for chosen in ({"vehicle_id": car_of_ana}, {"vehicle_id": "no-existe"}, {"model_id": "no"})
    ]

    assert answers[0]["items"] == []
    assert answers[0]["total"] == 0
    assert answers[0] == answers[1] == answers[2]
