"""Lo que vale en un codigo de averia, sin base de datos (OBD-R002, OBD-R003, OBD-R009)."""

from __future__ import annotations

import pytest

from app.contexts.obd.domain.values import (
    Cause,
    CodeKey,
    Likelihood,
    Symptom,
    System,
    also_for,
    brand_key_of,
    system_of,
    valid_brand,
    valid_causes,
    valid_code,
    valid_description,
    valid_symptoms,
    valid_title,
)
from app.shared.errors import ValidationError


def _rejected_field(error: pytest.ExceptionInfo[ValidationError]) -> object:
    return error.value.details["fields"]


@pytest.mark.parametrize(
    ("written", "kept"),
    [("p1 234", "P1234"), ("P0300", "P0300"), (" u 0 1 0 0 ", "U0100"), ("b3fff", "B3FFF")],
)
def test_a_code_is_kept_in_capitals_and_without_spaces(written: str, kept: str) -> None:
    assert valid_code(written) == kept


@pytest.mark.parametrize("written", ["P4000", "X0100", "P00G0", "P030", "P03000", ""])
def test_a_code_that_is_not_one_is_rejected(written: str) -> None:
    """AC-205."""
    with pytest.raises(ValidationError) as rejected:
        valid_code(written)

    assert _rejected_field(rejected) == ["code"]


def test_a_brand_is_kept_as_written_without_extra_spaces() -> None:
    assert valid_brand("  Mercedes   Benz ") == "Mercedes Benz"
    assert valid_brand("a" * 40) == "a" * 40
    assert valid_brand(None) is None


@pytest.mark.parametrize("written", ["", "   ", "¡...!", "+", "Лада", "a" * 41])
def test_a_brand_that_cannot_be_compared_is_rejected(written: str) -> None:
    """AC-205. Sin letras ni numeros que comparar, se confundiria con el generico."""
    with pytest.raises(ValidationError) as rejected:
        valid_brand(written)

    assert _rejected_field(rejected) == ["brand"]


def test_the_same_brand_written_otherwise_is_the_same_key() -> None:
    """AC-106 (VEH-R006)."""
    assert CodeKey.of("P1234", "SEAT") == CodeKey.of("P1234", "Seat")
    assert CodeKey.of("P1234", "Škoda") == CodeKey.of("P1234", "skoda")
    assert CodeKey.of("P1234", "Seat") != CodeKey.of("P1234", "Ford")


def test_a_generic_code_has_an_empty_brand_key() -> None:
    assert CodeKey.of("P0300", None) == CodeKey("P0300", "")
    assert brand_key_of(None) == ""


@pytest.mark.parametrize("brand", ["Volkswagen", "VOLKSWAGEN", "Volks-Wagen"])
def test_volkswagen_codes_also_serve_its_group(brand: str) -> None:
    """AC-013 y AC-112 (OBD-R009)."""
    assert also_for(brand_key_of(brand)) == ("Audi", "Cupra", "Seat", "Skoda")


def test_peugeot_codes_also_serve_citroen() -> None:
    """AC-014 (OBD-R009)."""
    assert also_for(brand_key_of("peugeot")) == ("Citroën",)


@pytest.mark.parametrize("brand", [None, "Seat", "Audi", "Citroën", "Ford"])
def test_other_codes_serve_no_other_brand(brand: str | None) -> None:
    """Un codigo propio de Seat es solo de Seat (AC-111)."""
    assert also_for(brand_key_of(brand)) == ()


@pytest.mark.parametrize(
    ("code", "system"),
    [
        ("P0300", System.POWERTRAIN),
        ("C0035", System.CHASSIS),
        ("B0001", System.BODY),
        ("U0100", System.NETWORK),
    ],
)
def test_the_system_comes_from_the_first_letter(code: str, system: System) -> None:
    assert system_of(code) == system


def test_a_title_is_one_line_of_up_to_200_characters() -> None:
    assert valid_title("  Fallo de\n encendido ") == "Fallo de encendido"
    assert valid_title("a" * 200) == "a" * 200


@pytest.mark.parametrize("title", ["", "  ", "a" * 201])
def test_a_title_empty_or_too_long_is_rejected(title: str) -> None:
    """AC-205."""
    with pytest.raises(ValidationError) as rejected:
        valid_title(title)

    assert _rejected_field(rejected) == ["title"]


def test_a_description_keeps_its_line_breaks() -> None:
    assert valid_description("  Uno   dos \n\n  tres  ") == "Uno dos\n\ntres"
    assert valid_description("a" * 3000) == "a" * 3000


@pytest.mark.parametrize("description", [None, "", " \n "])
def test_a_blank_description_is_none(description: str | None) -> None:
    assert valid_description(description) is None


def test_a_description_too_long_is_rejected() -> None:
    """AC-205."""
    with pytest.raises(ValidationError) as rejected:
        valid_description("a" * 3001)

    assert _rejected_field(rejected) == ["description"]


def test_causes_go_from_the_most_to_the_least_likely() -> None:
    """AC-005. Las que no la dicen, al final; con la misma, en el orden en que llegan."""
    causes = [
        Cause("Ninguna", None),
        Cause("Baja", Likelihood.LOW),
        Cause("Alta", Likelihood.HIGH),
        Cause("Media", Likelihood.MEDIUM),
        Cause("Otra alta", Likelihood.HIGH),
    ]

    checked = valid_causes(causes)

    assert [cause.text for cause in checked] == ["Alta", "Otra alta", "Media", "Baja", "Ninguna"]


def test_a_cause_is_tidied_and_keeps_its_original() -> None:
    checked = valid_causes([Cause("  Bobina   averiada ", Likelihood.HIGH, "Faulty coil")])

    assert checked == (Cause("Bobina averiada", Likelihood.HIGH, "Faulty coil"),)


def test_no_causes_or_symptoms_is_empty() -> None:
    assert valid_causes(None) == ()
    assert valid_causes([]) == ()
    assert valid_symptoms(None) == ()


def test_ten_causes_and_ten_symptoms_are_accepted() -> None:
    assert len(valid_causes([Cause(f"Causa {n}") for n in range(10)])) == 10
    assert len(valid_symptoms([Symptom(f"Síntoma {n}") for n in range(10)])) == 10


@pytest.mark.parametrize(
    "causes",
    [
        [Cause(f"Causa {n}") for n in range(11)],
        [Cause("a" * 301)],
        [Cause("   ")],
    ],
)
def test_too_many_or_wrong_causes_are_rejected(causes: list[Cause]) -> None:
    """AC-205."""
    with pytest.raises(ValidationError) as rejected:
        valid_causes(causes)

    assert _rejected_field(rejected) == ["causes"]


@pytest.mark.parametrize(
    "symptoms",
    [[Symptom(f"Síntoma {n}") for n in range(11)], [Symptom("a" * 301)], [Symptom("")]],
)
def test_too_many_or_wrong_symptoms_are_rejected(symptoms: list[Symptom]) -> None:
    with pytest.raises(ValidationError) as rejected:
        valid_symptoms(symptoms)

    assert _rejected_field(rejected) == ["symptoms"]


def test_a_symptom_is_tidied_and_keeps_its_original() -> None:
    assert valid_symptoms([Symptom(" Tirones\n al acelerar ", "Jerking")]) == (
        Symptom("Tirones al acelerar", "Jerking"),
    )
