"""Comparar y ordenar textos sin que cuenten las mayusculas ni las tildes."""

from __future__ import annotations

import pytest

from app.shared.errors import ValidationError
from app.shared.text import comparable, one_line, plain, several_lines


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Citroën C4", "citroen c4"),
        ("ÁLVARO Nuño", "alvaro nuno"),
        ("A\u0301lvaro", "alvaro"),
        ("206+", "206+"),
        ("Юрий", "юрии"),
        ("", ""),
    ],
)
def test_case_and_accents_are_removed(text: str, expected: str) -> None:
    assert plain(text) == expected


def test_names_are_sorted_as_a_person_would() -> None:
    names = ["Zoe", "bruno", "Ana", "Álvaro"]

    assert sorted(names, key=plain) == ["Álvaro", "Ana", "bruno", "Zoe"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Škoda", "skoda"),
        ("SKODA", "skoda"),
        ("Mercedes-Benz", "mercedesbenz"),
        ("mercedes benz", "mercedesbenz"),
        ("Peugeot 206+", "peugeot206+"),
        ("¡...!", ""),
    ],
)
def test_comparable_keeps_only_letters_digits_and_plus(text: str, expected: str) -> None:
    """VEH-R006 y OBD-R002: no cuentan las mayusculas, las tildes, los espacios ni los signos."""
    assert comparable(text) == expected


def test_a_line_is_tidied() -> None:
    assert one_line("  Frenos:\n  la   pinza ", "title", "El título", 20) == "Frenos: la pinza"
    assert one_line("a" * 20, "title", "El título", 20) == "a" * 20


@pytest.mark.parametrize("text", ["", "  ", "¡...!", "a" * 21])
def test_a_line_that_says_nothing_or_too_much_is_rejected(text: str) -> None:
    with pytest.raises(ValidationError) as rejected:
        one_line(text, "title", "El título", 20)

    assert rejected.value.message == (
        "El título debe tener entre 1 y 20 caracteres, con alguna letra o número"
    )
    assert rejected.value.details == {"fields": ["title"]}


def test_several_lines_keep_their_breaks() -> None:
    assert several_lines("  Uno\n\n  dos \n", "notes", "Las notas no pueden", 20) == "Uno\n\n  dos"
    assert several_lines(" \n ", "notes", "Las notas no pueden", 20) is None


def test_too_many_lines_are_rejected() -> None:
    with pytest.raises(ValidationError) as rejected:
        several_lines("a" * 21, "notes", "Las notas no pueden", 20)

    assert rejected.value.message == "Las notas no pueden pasar de 20 caracteres"
    assert rejected.value.details == {"fields": ["notes"]}
