"""Coches de un taller: datos validos, archivo y privacidad (VEH-R002, VEH-R004 y VEH-R008)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.contexts.vehicles.domain.vehicle_unit import UnitChanges, VehicleUnit
from app.shared.errors import ConflictError, ValidationError

NOW = datetime(2026, 12, 22, tzinfo=UTC)
LATER = NOW + timedelta(days=1)
# Inventados: el VIN no corresponde a ningun fabricante.
VIN = "ZZZTEST0000000001"
CAR = VehicleUnit.create(
    "taller-a",
    NOW,
    alias="Ibiza rojo",
    model_id="ibiza",
    plate="0000BBB",
    vin=VIN,
    year=2001,
    mileage_km=214_000,
    color="Rojo",
    notes="Pierde aceite",
)

BAD_ALIAS = "El alias debe tener entre 1 y 60 caracteres"
BAD_PLATE = "La matrícula debe tener entre 1 y 15 letras o números"
BAD_VIN = "El VIN debe tener 17 letras o números, sin I, O ni Q"
BAD_YEAR = "El año debe estar entre 1950 y 2027"
BAD_MILEAGE = "El número de kilómetros debe estar entre 0 y 9999999"
BAD_COLOR = "El color debe tener entre 1 y 40 caracteres"
BAD_NOTES = "Las notas no pueden pasar de 2000 caracteres"


def test_alias_and_model_are_enough() -> None:
    """AC-002."""
    unit = VehicleUnit.create("taller-a", NOW, alias="Furgoneta", model_id="transit")

    assert unit == VehicleUnit(
        id=unit.id,
        workshop_id="taller-a",
        model_id="transit",
        alias="Furgoneta",
        plate=None,
        vin=None,
        year=None,
        mileage_km=None,
        color=None,
        notes=None,
        is_archived=False,
        created_at=NOW,
    )


def test_new_car_keeps_every_field() -> None:
    """AC-003."""
    expected = VehicleUnit(
        id=CAR.id,
        workshop_id="taller-a",
        model_id="ibiza",
        alias="Ibiza rojo",
        plate="0000BBB",
        vin=VIN,
        year=2001,
        mileage_km=214_000,
        color="Rojo",
        notes="Pierde aceite",
        created_at=NOW,
    )

    assert expected == CAR


def test_texts_are_tidied() -> None:
    """AC-003."""
    changed = CAR.changed(
        {
            "alias": "  El   de Lola ",
            "plate": " 0000-bbb ",
            "vin": "zzztest 000-0000001",
            "color": " Rojo  fuego ",
            "notes": "  Uno\n\n  dos \n",
        },
        NOW,
    )

    assert (changed.alias, changed.color) == ("El de Lola", "Rojo fuego")
    assert (changed.plate, changed.vin) == ("0000BBB", VIN)
    assert changed.notes == "Uno\n\n  dos"


@pytest.mark.parametrize(
    "changes",
    [
        {"alias": "a" * 60},
        {"alias": "¡!"},
        {"plate": "A" * 15},
        {"plate": "ÖAB1"},
        {"year": 1950},
        {"year": 2027},
        {"mileage_km": 0},
        {"mileage_km": 9_999_999},
        {"color": "c" * 40},
        {"notes": "n" * 2_000},
        {"plate": None, "vin": None, "year": None, "mileage_km": None},
        {"color": None, "notes": None},
    ],
)
def test_values_at_the_limit_are_valid(changes: UnitChanges) -> None:
    changed = CAR.changed(changes, NOW)

    assert {field: getattr(changed, field) for field in changes} == changes


@pytest.mark.parametrize(
    ("changes", "message", "field"),
    [
        ({"alias": "  "}, BAD_ALIAS, "alias"),
        ({"alias": "a" * 61}, BAD_ALIAS, "alias"),
        ({"plate": ""}, BAD_PLATE, "plate"),
        ({"plate": " - "}, BAD_PLATE, "plate"),
        ({"plate": "0000/BBB"}, BAD_PLATE, "plate"),
        ({"plate": "A" * 16}, BAD_PLATE, "plate"),
        ({"vin": ""}, BAD_VIN, "vin"),
        ({"vin": VIN[:-1]}, BAD_VIN, "vin"),
        ({"vin": VIN + "1"}, BAD_VIN, "vin"),
        ({"vin": VIN[:-1] + "I"}, BAD_VIN, "vin"),
        ({"vin": VIN[:-1] + "o"}, BAD_VIN, "vin"),
        ({"vin": VIN[:-1] + "Q"}, BAD_VIN, "vin"),
        ({"vin": VIN[:-1] + "Ñ"}, BAD_VIN, "vin"),
        ({"year": 1949}, BAD_YEAR, "year"),
        ({"year": 2028}, BAD_YEAR, "year"),
        ({"mileage_km": -1}, BAD_MILEAGE, "mileage_km"),
        ({"mileage_km": 10_000_000}, BAD_MILEAGE, "mileage_km"),
        ({"color": " "}, BAD_COLOR, "color"),
        ({"color": "c" * 41}, BAD_COLOR, "color"),
        ({"notes": "n" * 2_001}, BAD_NOTES, "notes"),
    ],
)
def test_invalid_values_are_rejected(changes: UnitChanges, message: str, field: str) -> None:
    """AC-206. El mensaje no repite lo escrito."""
    with pytest.raises(ValidationError) as rejected:
        CAR.changed(changes, NOW)

    assert (rejected.value.message, rejected.value.details) == (message, {"fields": [field]})


def test_new_car_is_checked_too() -> None:
    with pytest.raises(ValidationError):
        VehicleUnit.create("taller-a", NOW, alias="", model_id="ibiza")


@pytest.mark.parametrize("notes", ["", " \n "])
def test_blank_notes_are_no_notes(notes: str) -> None:
    assert CAR.changed({"notes": notes}, NOW).notes is None


def test_change_leaves_the_rest_as_it_was() -> None:
    """AC-004."""
    changed = CAR.changed({"mileage_km": 215_300, "plate": None}, LATER)

    assert (changed.mileage_km, changed.plate) == (215_300, None)
    assert changed.changed({"mileage_km": 214_000, "plate": "0000BBB"}, LATER) == CAR


def test_archiving_keeps_the_data() -> None:
    """AC-005."""
    archived = CAR.changed({"is_archived": True}, LATER)

    assert archived.is_archived
    assert archived.vin == VIN
    assert archived.changed({"is_archived": False}, LATER) == CAR


def test_private_data_is_not_shown_in_a_log() -> None:
    """AC-211."""
    shown = repr(CAR)

    assert CAR.id in shown
    assert not [text for text in ("Ibiza rojo", "0000BBB", VIN, "Pierde aceite") if text in shown]


def test_customer_can_be_chosen_changed_and_removed() -> None:
    """CUS-R002: como mucho uno, y puede no tener ninguno."""
    owned = VehicleUnit.create("taller-a", NOW, alias="Otro", model_id="ibiza", customer_id="paco")

    assert owned.customer_id == "paco"
    assert owned.changed({"customer_id": "lola"}, LATER).customer_id == "lola"
    assert owned.changed({"customer_id": None}, LATER).customer_id is None
    assert CAR.customer_id is None


def test_only_an_archived_car_can_be_deleted() -> None:
    """AC-012 y AC-212 (VEH-R008)."""
    CAR.changed({"is_archived": True}, LATER).ensure_deletable()

    with pytest.raises(ConflictError, match="Archiva el coche antes de eliminarlo"):
        CAR.ensure_deletable()
