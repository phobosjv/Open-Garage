"""El fichero de datos que carga la migracion del catalogo (ADR-0030, punto 5).

AC-401, AC-402 y AC-406, en lo que toca a la herramienta. Con codigos inventados.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from obd_catalog.catalog import MANUFACTURER_LIST, OBDB, OBDEX, catalog_rows, write_catalog
from obd_catalog.sources import Cause, SourceCode, SourceError

GENERIC = SourceCode(
    code="P0999",
    brand=None,
    title="Invented Misfire",
    description="First line.\nSecond line.",
    causes=(Cause("Vacuum leak", "high"), Cause("Bad fuel", None)),
    symptoms=("Rough idle",),
)
BARE = SourceCode(code="P0998", brand=None, title="Invented Sensor")
FORD = SourceCode(code="P1000", brand="Ford", title="OBD Systems Readiness Test Not Complete")
SEAT = SourceCode(code="P0999", brand="Seat", title="Invented Seat Code")
HYUNDAI = SourceCode(code="P1000", brand="Hyundai", title="Invented Hyundai Code")
SPANISH = {
    "Invented Misfire": "Fallo de encendido inventado",
    "Vacuum leak": "Toma de aire",
    "Bad fuel": "Combustible en mal estado",
    "Rough idle": "Ralentí irregular",
    "Invented Sensor": "Sensor inventado",
    "OBD Systems Readiness Test Not Complete": "Prueba de preparación del OBD sin terminar",
    "Invented Seat Code": "Código de Seat inventado",
    "Invented Hyundai Code": "Código de Hyundai inventado",
}


def _rows() -> list[dict[str, object]]:
    by_origin = {OBDEX: [GENERIC, BARE], MANUFACTURER_LIST: [FORD, SEAT], OBDB: [HYUNDAI]}
    return catalog_rows(by_origin, SPANISH)


def test_a_generic_code_carries_its_texts_and_their_originals() -> None:
    """AC-401: titulo, causas y sintomas en español, con su original; la descripcion, en ingles."""
    generic = next(row for row in _rows() if row["code"] == "P0999" and row["brand"] is None)

    assert generic == {
        "code": "P0999",
        "brand": None,
        "origin": "obdex",
        "title": "Fallo de encendido inventado",
        "title_en": "Invented Misfire",
        "description_en": "First line.\nSecond line.",
        "causes": [
            {"text": "Toma de aire", "text_en": "Vacuum leak", "likelihood": "high"},
            {"text": "Combustible en mal estado", "text_en": "Bad fuel", "likelihood": None},
        ],
        "symptoms": [{"text": "Ralentí irregular", "text_en": "Rough idle"}],
        "translated": ["title", "causes", "symptoms"],
    }


def test_a_code_without_lists_has_only_its_title_translated() -> None:
    bare = next(row for row in _rows() if row["code"] == "P0998")

    assert bare["description_en"] is None
    assert bare["causes"] == []
    assert bare["symptoms"] == []
    assert bare["translated"] == ["title"]


def test_brand_codes_carry_their_brand_and_their_source() -> None:
    """AC-402 y AC-406."""
    origins = {(row["code"], row["brand"]): row["origin"] for row in _rows()}

    assert origins[("P1000", "Ford")] == "manufacturer_list"
    assert origins[("P0999", "Seat")] == "manufacturer_list"
    assert origins[("P1000", "Hyundai")] == "obdb"


def test_codes_go_in_order_with_the_generic_one_first() -> None:
    order = [(row["code"], row["brand"]) for row in _rows()]

    assert order == [
        ("P0998", None),
        ("P0999", None),
        ("P0999", "Seat"),
        ("P1000", "Ford"),
        ("P1000", "Hyundai"),
    ]


def test_without_every_translation_there_is_no_file() -> None:
    spanish = {en: es for en, es in SPANISH.items() if en not in {"Bad fuel", "Rough idle"}}

    with pytest.raises(SourceError, match="Faltan 2 textos por traducir"):
        catalog_rows({OBDEX: [GENERIC]}, spanish)


def test_a_repeated_code_and_brand_is_rejected() -> None:
    """OBD-R002: la migracion no podria guardar los dos."""
    with pytest.raises(SourceError, match="1 códigos salen repetidos, como P1000 de Ford"):
        catalog_rows({MANUFACTURER_LIST: [FORD], OBDB: [FORD]}, SPANISH)


def test_the_file_has_one_readable_line_per_code(tmp_path: Path) -> None:
    path = tmp_path / "codigos.jsonl"

    write_catalog(_rows(), path)

    content = path.read_bytes()
    assert b"\r" not in content
    lines = content.decode("utf-8").splitlines()
    assert [json.loads(line) for line in lines] == _rows()
    assert "Ralentí irregular" in lines[1]
    assert lines[1].startswith('{"brand": null, "causes": ')
