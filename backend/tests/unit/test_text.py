"""Comparar y ordenar textos sin que cuenten las mayusculas ni las tildes."""

from __future__ import annotations

import pytest

from app.shared.text import plain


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
