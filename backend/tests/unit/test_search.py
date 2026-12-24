"""Las palabras que se escriben para buscar (SEA-R005)."""

from __future__ import annotations

import pytest

from app.shared.errors import ValidationError
from app.shared.search import mention_all, search_words


def _keys(text: str) -> list[str]:
    return [word.key for word in search_words(text)]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Presión ACEITE", ["presion", "aceite"]),
        ("  Año\n2001\t", ["ano", "2001"]),
        ("CX-5", ["cx5"]),
        ("5W-30, 5w30", ["5w30"]),
        ("Юрий", ["юрии"]),
    ],
)
def test_only_letters_and_numbers_count(text: str, expected: list[str]) -> None:
    assert _keys(text) == expected


def test_words_that_say_nothing_are_left_out() -> None:
    """AC-102."""
    assert _keys("El par de apriete de la culata") == ["par", "apriete", "culata"]
    assert _keys("de la") == ["de", "la"]


def test_orders_of_a_search_engine_are_only_words() -> None:
    """AC-103."""
    assert _keys('"par*" AND (culata) OR text:-') == ["par", "and", "culata", "or", "text"]


@pytest.mark.parametrize("text", ["", "   ", "¡¿...?!", "- * -"])
def test_text_without_words_is_rejected(text: str) -> None:
    """AC-205: sin palabras saldria todo."""
    with pytest.raises(ValidationError, match=r"^Escribe alguna letra o número$") as rejected:
        search_words(text)

    assert rejected.value.details == {"fields": ["text"]}


def test_longest_search_that_is_accepted() -> None:
    assert _keys("a" * 200) == ["a" * 200]
    with pytest.raises(ValidationError, match=r"^La búsqueda no puede pasar de 200 caracteres$"):
        search_words("a" * 201)


def test_ten_words_are_accepted() -> None:
    """Las repetidas y las que no dicen nada no cuentan."""
    ten = "uno dos tres cuatro cinco seis siete ocho nueve diez"

    assert len(_keys(f"{ten} de la uno DOS")) == 10
    with pytest.raises(ValidationError, match=r"^Usa 10 palabras como mucho$"):
        search_words(f"{ten} once")


@pytest.mark.parametrize(
    ("text", "is_found"),
    [
        ("ibiza rojo", True),
        ("rojo 0000", True),
        ("biza", True),
        ("0000-bbb", True),
        ("ibiza azul", False),
        ("ibiza0000", False),
    ],
)
def test_every_word_must_be_in_some_text(text: str, is_found: bool) -> None:
    assert mention_all(("Ibiza Rojo", None, "0000BBB"), search_words(text)) is is_found


def test_nothing_known_is_never_found() -> None:
    assert not mention_all((None, ""), search_words("ibiza"))
