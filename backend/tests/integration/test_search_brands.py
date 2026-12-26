"""Los generales y los de su marca, al buscar para un coche (SEA-R008, DOC-R002).

Todo es inventado (TEST-R006).
"""

from __future__ import annotations

from collections.abc import Callable

import pytest
from documents_support import Json, url
from fastapi.testclient import TestClient
from search_support import fits, new_car, new_model, shelved, titles

from app.container import Container
from app.contexts.identity.domain.account import Account

pytestmark = pytest.mark.usefixtures("no_initial_models")

SignIn = Callable[..., TestClient]
GENERAL = ("Manual general", "general")
OF_SUZUKI = ("Manual de Suzuki", "general")
OF_MERCEDES = ("Manual de Mercedes", "general")


def _four_documents(owner: TestClient, category: str) -> list[Json]:
    """General, de la marca Suzuki, de la marca Mercedes y sin nada."""
    without = shelved(owner, category, "Manual sin nada")
    assert owner.patch(url(without), json={"is_general": False}).status_code == 200
    return [
        shelved(owner, category, "Manual general", is_general="true"),
        shelved(owner, category, "Manual de Suzuki", brands=["suzuki"]),
        shelved(owner, category, "Manual de Mercedes", brands=["Mercedes Benz"]),
        without,
    ]


def test_a_car_gets_the_general_ones_and_those_of_its_brand(
    app_container: Container, owner: TestClient, category: str, paco: Account
) -> None:
    """AC-013."""
    swift = new_model(app_container, brand="Suzuki", name="Swift")
    new_model(app_container, brand="Mercedes-Benz", name="Clase A")
    car = new_car(app_container, paco.workshop_id, swift, "Swift gris")
    _four_documents(owner, category)

    assert sorted(fits(owner, vehicle_id=car)) == [OF_SUZUKI, GENERAL]
    assert sorted(fits(owner, model_id=swift.id)) == [OF_SUZUKI, GENERAL]
    every = ["Manual de Mercedes", "Manual de Suzuki", "Manual general", "Manual sin nada"]
    assert sorted(titles(owner, "manual")) == every
    assert titles(owner, "suzuki") == ["Manual de Suzuki"]


def test_shared_ones_follow_the_brand_in_other_workshops(
    app_container: Container,
    owner: TestClient,
    signed_in: SignIn,
    category: str,
    ana: Account,
) -> None:
    """AC-013: un manual de Suzuki no sale en un Mercedes de otro taller.

    Mientras no se comparten, ni el general ni el de su marca (TEST-R010).
    """
    new_model(app_container, brand="Suzuki", name="Swift")
    class_a = new_model(app_container, brand="Mercedes-Benz", name="Clase A")
    documents = _four_documents(owner, category)
    car_of_ana = new_car(app_container, ana.workshop_id, class_a, "Clase A blanco")
    admin = signed_in(ana.username)
    assert fits(admin, vehicle_id=car_of_ana) == []
    assert titles(admin, "mercedes") == []

    for document in documents:
        assert owner.put(url(document, "/sharing")).status_code == 204

    assert sorted(fits(admin, vehicle_id=car_of_ana)) == [OF_MERCEDES, GENERAL]
    assert titles(admin, "mercedes") == ["Manual de Mercedes"]
