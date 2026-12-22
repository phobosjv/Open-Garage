"""Modelos de vehiculo: que los identifica y que datos valen (VEH-R003 y VEH-R006)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.contexts.vehicles.domain.vehicle_model import (
    Fuel,
    ModelChanges,
    VehicleKind,
    VehicleModel,
)
from app.shared.errors import ValidationError

NOW = datetime(2026, 12, 22, tzinfo=UTC)
IBIZA = VehicleModel(
    id="ibiza",
    kind=VehicleKind.CAR,
    brand="SEAT",
    name="Ibiza",
    year_from=1999,
    year_to=2002,
    fuel=Fuel.DIESEL,
    displacement_cc=1896,
    power_cv=90,
)

NEEDS_ENGINE = "Indica el código de motor, o la cilindrada y la potencia"
BAD_BRAND = "La marca debe tener entre 1 y 40 caracteres, con alguna letra o número"
BAD_NAME = "El nombre debe tener entre 1 y 60 caracteres, con alguna letra o número"
BAD_CODE = "El código de motor debe tener entre 1 y 20 caracteres, con alguna letra o número"
BAD_FIRST_YEAR = "El primer año debe estar entre 1950 y 2027"
BAD_LAST_YEAR = "El último año debe estar entre 1950 y 2027"
BAD_DISPLACEMENT = "La cilindrada debe estar entre 20 y 10000"
BAD_POWER = "La potencia debe estar entre 1 y 2000"


def _create(**changes: object) -> VehicleModel:
    data: dict[str, object] = {
        "kind": VehicleKind.CAR,
        "brand": "SEAT",
        "name": "Ibiza",
        "year_from": 1999,
        "fuel": Fuel.DIESEL,
        **changes,
    }
    return VehicleModel.create(NOW, **data)  # type: ignore[arg-type]


def test_new_model_keeps_every_field() -> None:
    model = _create(year_to=2002, displacement_cc=1896, power_cv=90, engine_code="ALH")

    assert model == VehicleModel(
        id=model.id,
        kind=VehicleKind.CAR,
        brand="SEAT",
        name="Ibiza",
        year_from=1999,
        year_to=2002,
        fuel=Fuel.DIESEL,
        displacement_cc=1896,
        power_cv=90,
        engine_code="ALH",
    )
    assert model.id != _create(engine_code="ALH").id


def test_texts_are_tidied_and_the_engine_code_is_uppercase() -> None:
    model = _create(brand="  Alfa   Romeo ", name=" Serie  3 ", engine_code=" m57  d30 ")

    assert (model.brand, model.name, model.engine_code) == ("Alfa Romeo", "Serie 3", "M57 D30")


@pytest.mark.parametrize(
    "engine",
    [
        {"engine_code": "ALH"},
        {"displacement_cc": 1896, "power_cv": 90},
        {"fuel": Fuel.ELECTRIC, "power_cv": 136},
        {"fuel": Fuel.ELECTRIC, "engine_code": "EM57"},
    ],
)
def test_minimum_engine_data(engine: dict[str, object]) -> None:
    """AC-105."""
    assert _create(**engine)


@pytest.mark.parametrize(
    ("engine", "message", "fields"),
    [
        ({}, NEEDS_ENGINE, ["displacement_cc", "power_cv"]),
        ({"displacement_cc": 1896}, NEEDS_ENGINE, ["power_cv"]),
        ({"power_cv": 90}, NEEDS_ENGINE, ["displacement_cc"]),
        ({"fuel": Fuel.ELECTRIC}, "Indica el código de motor o la potencia", ["power_cv"]),
        (
            {"fuel": Fuel.ELECTRIC, "power_cv": 136, "displacement_cc": 1896},
            "Un vehículo eléctrico no tiene cilindrada",
            ["displacement_cc"],
        ),
        (
            {"fuel": Fuel.ELECTRIC, "engine_code": "EM57", "displacement_cc": 1896},
            "Un vehículo eléctrico no tiene cilindrada",
            ["displacement_cc"],
        ),
    ],
)
def test_incomplete_or_impossible_engine(
    engine: dict[str, object], message: str, fields: list[str]
) -> None:
    """AC-205."""
    with pytest.raises(ValidationError) as rejected:
        _create(**engine)

    assert (rejected.value.message, rejected.value.details) == (message, {"fields": fields})


@pytest.mark.parametrize(
    "changes",
    [
        {"brand": "b" * 40},
        {"name": "n" * 60},
        {"name": "7"},
        {"engine_code": "C" * 20},
        {"year_from": 1950},
        {"year_from": 2027, "year_to": 2027},
        {"year_from": 1999, "year_to": 1999},
        {"year_to": None},
        {"displacement_cc": 20},
        {"displacement_cc": 10_000},
        {"power_cv": 1},
        {"power_cv": 2_000},
    ],
)
def test_values_at_the_limit_are_valid(changes: ModelChanges) -> None:
    changed = IBIZA.changed(changes, NOW)

    assert {field: getattr(changed, field) for field in changes} == changes


@pytest.mark.parametrize(
    ("changes", "message", "field"),
    [
        ({"brand": " "}, BAD_BRAND, "brand"),
        ({"brand": "b" * 41}, BAD_BRAND, "brand"),
        ({"brand": "-+-"}, BAD_BRAND, "brand"),
        ({"name": ""}, BAD_NAME, "name"),
        ({"name": "n" * 61}, BAD_NAME, "name"),
        ({"name": "¿?"}, BAD_NAME, "name"),
        ({"engine_code": ""}, BAD_CODE, "engine_code"),
        ({"engine_code": "C" * 21}, BAD_CODE, "engine_code"),
        ({"engine_code": "--"}, BAD_CODE, "engine_code"),
        ({"year_from": 1949}, BAD_FIRST_YEAR, "year_from"),
        ({"year_from": 2028, "year_to": None}, BAD_FIRST_YEAR, "year_from"),
        ({"year_to": 2028}, BAD_LAST_YEAR, "year_to"),
        ({"year_to": 1998}, "El último año no puede ser anterior al primero", "year_to"),
        ({"displacement_cc": 19}, BAD_DISPLACEMENT, "displacement_cc"),
        ({"displacement_cc": 10_001}, BAD_DISPLACEMENT, "displacement_cc"),
        ({"power_cv": 0}, BAD_POWER, "power_cv"),
        ({"power_cv": 2_001}, BAD_POWER, "power_cv"),
        ({"power_cv": None}, NEEDS_ENGINE, "power_cv"),
    ],
)
def test_invalid_values_are_rejected(changes: ModelChanges, message: str, field: str) -> None:
    """AC-205. Se comprueba el modelo entero, tambien al corregirlo."""
    with pytest.raises(ValidationError) as rejected:
        IBIZA.changed(changes, NOW)

    assert (rejected.value.message, rejected.value.details) == (message, {"fields": [field]})


def test_change_leaves_the_rest_as_it_was() -> None:
    changed = IBIZA.changed({"power_cv": 110, "year_to": None}, NOW)

    assert (changed.power_cv, changed.year_to) == (110, None)
    assert changed.changed({"power_cv": 90, "year_to": 2002}, NOW) == IBIZA


@pytest.mark.parametrize(
    "changes",
    [
        {"brand": "Séat"},
        {"brand": "s.e.a.t"},
        {"name": "IBIZA"},
        {"name": "Ibi-za"},
        {"kind": VehicleKind.VAN},
    ],
)
def test_same_model_written_differently(changes: ModelChanges) -> None:
    """AC-101."""
    assert IBIZA.changed(changes, NOW).identity_key == IBIZA.identity_key


@pytest.mark.parametrize(
    "changes",
    [
        {"brand": "Cupra"},
        {"name": "Ibiza+"},
        {"year_from": 1998},
        {"year_to": 2001},
        {"year_to": None},
        {"fuel": Fuel.PETROL},
        {"displacement_cc": 1900},
        {"power_cv": 110},
        {"engine_code": "ALH"},
    ],
)
def test_different_model(changes: ModelChanges) -> None:
    """AC-102."""
    assert IBIZA.changed(changes, NOW).identity_key != IBIZA.identity_key


def test_engine_code_is_compared_without_signs() -> None:
    with_dash = IBIZA.changed({"engine_code": "M57-D30"}, NOW)

    assert with_dash.identity_key == IBIZA.changed({"engine_code": "m57 d30"}, NOW).identity_key


def test_absent_data_does_not_take_the_place_of_another() -> None:
    only_displacement = _create(displacement_cc=90, engine_code="ALH")

    assert only_displacement.identity_key != _create(power_cv=90, engine_code="ALH").identity_key


def test_keys_for_searching() -> None:
    model = _create(brand="Citroën", name="C4 Grand-Picasso", engine_code="DV6")

    assert (model.brand_key, model.name_key) == ("citroen", "c4grandpicasso")
