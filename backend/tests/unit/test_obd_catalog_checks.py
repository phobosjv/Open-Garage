"""Las comprobaciones de la traduccion del catalogo de codigos de averia (AC-403)."""

from __future__ import annotations

import pytest

from obd_catalog.checks import glossary_from_rows, load_glossary, problems
from obd_catalog.memory import LIMITS, load

GLOSSARY = glossary_from_rows(
    [
        {"en": "misfire", "es": "fallo de encendido|fallos de encendido"},
        {"en": "spark plug", "es": "bujía"},
        {"en": "plug", "es": "clavija"},
        {"en": "bank", "es": "bancada"},
        {"en": "O2 sensor", "es": "sonda lambda"},
        {"en": "faulty", "es": "averiad|defectuos"},
        {"en": "MIL", "es": "testigo de avería"},
    ]
)


def check(en: str, es: str, limit: int = 200) -> list[str]:
    return problems(en, es, GLOSSARY, limit)


def test_a_good_translation_passes() -> None:
    assert check("Cylinder 1 Misfire Detected", "Fallo de encendido en el cilindro 1") == []


def test_glossary_forms_plurals_and_roots_are_accepted() -> None:
    assert check("Faulty spark plugs", "Bujías averiadas") == []
    assert check("Misfires on bank 2", "Fallos de encendido en la bancada 2") == []


def test_a_glossary_term_translated_otherwise_is_reported() -> None:
    assert check("Worn spark plug", "Vela gastada") == ["«spark plug» se traduce «bujía»"]


def test_longer_terms_go_first() -> None:
    """«Spark plug» no pide tambien la traduccion de «plug»."""
    assert check("Spark plug", "Bujía") == []


def test_a_mapped_acronym_need_not_stay() -> None:
    assert check("O2 Sensor Heater Bank 1", "Calefacción de la sonda lambda, bancada 1") == []
    assert check("MIL on", "Testigo de avería encendido") == []


def test_acronyms_and_codes_stay() -> None:
    assert check("EGR valve stuck, sets P0401", "Válvula EGR bloqueada; guarda P0401") == []
    assert check("EGR valve stuck", "Válvula de recirculación bloqueada") == [
        "faltan siglas o códigos: EGR"
    ]
    assert check("Sets P0401", "Guarda P0410") == [
        "faltan siglas o códigos: P0401",
        "cambian los números: 0401 → 0410",
    ]


def test_numbers_stay() -> None:
    assert check("Bank 1 Sensor 2", "Bancada 1, sensor 2") == []
    assert check("Bank 1 Sensor 2", "Bancada 1, sensor 3") == ["cambian los números: 1 2 → 1 3"]
    assert check("At least 1,000 revolutions", "Al menos 1.000 vueltas") == []


def test_units_stay() -> None:
    assert check("Below 5 V", "Por debajo de 5 V") == []
    assert check("Charges at 14 Volt", "Carga a 14 V") == []
    assert check("Below 5 V", "Por debajo de 5 voltios") == ["cambian las unidades: V → -"]


def test_shape() -> None:
    assert check("Misfire", "") == ["sin traducir"]
    assert check("Rough road", "Camino  malo") == ["espacios de más o saltos de línea"]
    assert check("Misfire (random)", "Fallo de encendido aleatorio") == ["cambian los paréntesis"]
    assert check("Misfire", "Fallo de encendido", limit=10) == ["más de 10 caracteres"]


def test_an_untranslated_text_is_reported() -> None:
    assert "igual que el original" in check("Water in fuel", "Water in fuel")
    assert check("EVAP", "EVAP") == []


def test_a_glossary_row_needs_both_sides() -> None:
    with pytest.raises(ValueError, match="incompleta"):
        glossary_from_rows([{"en": "misfire", "es": " | "}])


def test_the_glossary_loads() -> None:
    terms = load_glossary()
    assert len({term.en.lower() for term in terms}) == len(terms)


def test_every_saved_translation_passes_the_checks() -> None:
    """Lo que ya esta en la memoria pasa las comprobaciones con el glosario de hoy (AC-403)."""
    glossary = load_glossary()
    failed = {
        en: found
        for en, each in load().items()
        if (found := problems(en, each.es, glossary, LIMITS[each.kind]))
    }
    assert failed == {}
