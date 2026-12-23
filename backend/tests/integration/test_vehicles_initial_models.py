"""La lista de modelos de partida, tal como la deja la migracion (AC-011)."""

from __future__ import annotations

import csv
import sqlite3
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from vehicles_support import NOW, a_model, a_unit, add

from app.config import Settings
from app.container import Container
from app.contexts.identity.domain.account import Account
from app.contexts.vehicles.domain.vehicle_model import Fuel, VehicleKind, VehicleModel
from app.contexts.vehicles.ports.repositories import ModelFilters
from app.platform.migrations import ALEMBIC_DIR, migrate
from app.shared.pagination import Page

LIST = ALEMBIC_DIR / "versions" / "20261222_2200_modelos_de_partida.csv"
TOTAL = 3069

# Un modelo de la lista, con otra marca escrita y otro identificador.
OWN = {"brand": "Seat", "name": "ibiza ii 6k", "year_from": 1993, "year_to": 2002}


@pytest.fixture
def alembic_config(settings: Settings) -> Config:
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    config.set_main_option("sqlalchemy.url", settings.database_url)
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    return config


def _models(container: Container, brand: str | None = None) -> list[VehicleModel]:
    found: list[VehicleModel] = []
    with container.vehicles_reading() as store:
        while page := store.models.list_page(
            ModelFilters(brand=brand), Page(limit=100, offset=len(found))
        ).items:
            found.extend(page)
    return found


def _described(model: VehicleModel) -> tuple[object, ...]:
    engine = (model.fuel.value, model.displacement_cc, model.power_cv)
    return (model.kind.value, model.brand, model.name, model.year_from, model.year_to, *engine)


def _number(text: str) -> int | None:
    return int(text) if text else None


def test_new_installation_starts_with_the_approved_list(container: Container) -> None:
    with LIST.open(encoding="utf-8", newline="") as file:
        approved = {
            (
                *(line[name] for name in ("kind", "brand", "name")),
                *(_number(line[name]) for name in ("year_from", "year_to")),
                line["fuel"],
                *(_number(line[name]) for name in ("displacement_cc", "power_cv")),
            )
            for line in csv.DictReader(file)
        }

    models = _models(container)

    assert len(models) == len(approved) == TOTAL
    assert {_described(each) for each in models} == approved


def test_initial_models_follow_the_rules_of_the_domain(container: Container) -> None:
    models = _models(container)

    assert [each.changed({}, NOW) for each in models] == models
    assert len({each.identity_key for each in models}) == TOTAL
    assert len({each.brand for each in models}) == len({each.brand_key for each in models})


def test_initial_models_are_stored_like_any_other(
    container: Container, saved: Callable[[], dict[str, list[sa.Row]]]
) -> None:
    """La migracion calcula las claves por su cuenta, y tienen que salir las mismas."""
    before = saved()

    models = _models(container)
    with container.vehicles_transaction() as store:
        for model in models:
            store.models.update(model)

    assert saved() == before


def test_initial_models_have_the_same_id_everywhere(container: Container) -> None:
    """Cambiarlo haria distintas las instalaciones nuevas de las que ya existen."""
    [model] = [
        each
        for each in _models(container, "SEAT")
        if each.name == "Ibiza II (6K)" and (each.displacement_cc, each.power_cv) == (1896, 90)
    ]

    assert model.id == "65100095-5d46-5420-a467-ab0a2c4063fa"


def test_previous_installation_keeps_its_own_models(
    settings: Settings, alembic_config: Config
) -> None:
    """Ni se repite el que ya estaba, ni aparece la marca escrita de dos formas."""
    command.upgrade(alembic_config, "0004")
    container = Container(settings)
    own = a_model(**OWN)
    add(container.vehicles_transaction, own)

    migrate(settings)

    seat = _models(container, "SEAT")
    assert [each for each in seat if each.identity_key == own.identity_key] == [own]
    assert {each.brand for each in seat} == {"Seat"}
    assert len(_models(container)) == TOTAL
    container.engine.dispose()


def test_deleted_initial_model_does_not_come_back(settings: Settings, container: Container) -> None:
    deleted = _models(container, "SEAT")[0]
    with container.vehicles_transaction() as store:
        store.models.delete(deleted.id)

    migrate(settings)

    assert deleted not in _models(container, "SEAT")


def test_any_account_finds_them(
    signed_in: Callable[..., TestClient], add_account: Callable[..., Account], paco: Account
) -> None:
    add_account(paco.workshop_id, "lola")

    found = signed_in("lola").get("/api/v1/vehicle-models", params={"brand": "citroen"}).json()

    assert found["items"]
    assert {each["brand"] for each in found["items"]} == {"Citroën"}


def test_migration_can_be_undone_without_losing_cars(
    settings: Settings, alembic_config: Config
) -> None:
    command.upgrade(alembic_config, "head")
    container = Container(settings)
    used = _models(container, "SEAT")[0]
    own = VehicleModel.create(
        datetime(2026, 12, 22, tzinfo=UTC),
        kind=VehicleKind.CAR,
        brand="Marca propia",
        name="Modelo",
        year_from=2000,
        fuel=Fuel.ELECTRIC,
        power_cv=100,
    )
    add(container.vehicles_transaction, own)
    with closing(sqlite3.connect(settings.database_path)) as db:
        db.execute(
            "INSERT INTO workshop VALUES ('norte', 'Taller Norte', 1, '2026-12-22 10:00:00')"
        )
        db.commit()
    add(container.vehicles_transaction, a_unit("norte", used))
    container.engine.dispose()

    command.downgrade(alembic_config, "0004")

    container = Container(settings)
    assert _models(container) == [own, used]
    container.engine.dispose()
