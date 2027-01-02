"""La busqueda de codigos, ya partida (obd_spec.md, «Buscar»)."""

from __future__ import annotations

import pytest

from app.contexts.obd.domain.query import CodeQuery, search_key, words_of
from app.shared.errors import ValidationError


@pytest.mark.parametrize("text", [None, "", "   ", "¿?", " - / "])
def test_without_text_every_code_comes_out(text: str | None) -> None:
    assert CodeQuery.parse(text) == CodeQuery()


@pytest.mark.parametrize(
    ("text", "beginning"),
    [
        ("p0300", "P0300"),  # AC-001
        ("p 030", "P030"),  # AC-002
        ("P", "P"),
        ("u01", "U01"),
        (" c 0 0 3 5 ", "C0035"),
        ("b3FfF", "B3FFF"),
    ],
)
def test_a_code_or_its_beginning_is_searched_as_a_code(text: str, beginning: str) -> None:
    assert CodeQuery.parse(text) == CodeQuery(code_beginning=beginning)


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("P9999", ("p9999",)),  # AC-104: no puede ser el principio de un codigo
        ("P03000", ("p03000",)),
        ("P00G0", ("p00g0",)),
        ("ENCENDIDO fallo", ("encendido", "fallo")),  # AC-003
        ("misfire", ("misfire",)),  # AC-004
        ("encend", ("encend",)),  # AC-103
        ("Válvula EGR", ("valvula", "egr")),
        ("A/C", ("a", "c")),
        ("fallo FALLO Fallo", ("fallo",)),
    ],
)
def test_anything_else_is_searched_as_words(text: str, words: tuple[str, ...]) -> None:
    assert CodeQuery.parse(text) == CodeQuery(words=words)


def test_ten_different_words_are_accepted() -> None:
    text = " ".join(f"palabra{n}" for n in range(10))

    assert len(CodeQuery.parse(f"{text} palabra0").words) == 10


@pytest.mark.parametrize("text", [" ".join(f"palabra{n}" for n in range(11)), "a" * 201])
def test_too_many_words_or_characters_are_rejected(text: str) -> None:
    with pytest.raises(ValidationError) as rejected:
        CodeQuery.parse(text)

    assert rejected.value.details == {"fields": ["text"]}
    assert text not in rejected.value.message  # SEA-R006


def test_200_characters_are_accepted() -> None:
    assert CodeQuery.parse("a" * 200) == CodeQuery(words=("a" * 200,))


def test_the_search_key_has_the_words_of_both_titles() -> None:
    key = search_key("Fallo de encendido: cilindro 1", "Cylinder 1 Misfire Detected")

    assert key == "fallo de encendido cilindro 1 cylinder 1 misfire detected"


def test_a_code_of_the_admin_has_only_its_title_in_the_search_key() -> None:
    assert search_key("Sensor de presión del turbo", None) == "sensor de presion del turbo"


def test_words_have_no_capitals_accents_or_signs() -> None:
    assert words_of("Señal ÓPTIMA (banco_2)") == ("senal", "optima", "banco", "2")
