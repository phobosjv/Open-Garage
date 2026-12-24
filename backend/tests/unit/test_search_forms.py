"""Como cuentan las palabras de una busqueda (SEA-R005). Aqui, sin base de datos."""

from __future__ import annotations

import pytest

from app.shared.search import search_words

FOUND = [
    ("presion", "Presión de aceite"),
    ("PRESIÓN", "presio\u0301n"),
    ("año", "Ano 2001"),
    ("par", "Pares de apriete"),
    ("pares", "el par"),
    ("gas", "los gases"),
    ("gases", "un gas"),
    ("luces", "una luz"),
    ("luz", "las luces"),
    ("frenos", "un freno"),
    ("inyectores", "un inyector"),
    ("ejes", "el eje"),
    ("inyec", "Inyección directa"),
    ("2001", "20015"),
    ("5W30", "aceite 5W-30"),
    ("5W30", "aceite 5W 30"),
    ("5w-30", "aceite 5W30"),
    ("CX-5", "Mazda cx5"),
    ("cx5", "Mazda CX 5"),
    ("90Nm", "a 90 Nm"),
    ("06A905161B", "ref. 06a905161b"),
    ("06A-905-161-B", "06A 905 161 B"),
    ("frenos", "manual_frenos_ibiza.pdf"),
    ("cm3", "1900 cm³"),
    ("1900cm3", "1900 cm³"),
    ("mm²", "35 mm2"),
    ("nº", "Nº de bastidor"),
    ("3a", "la 3ª velocidad"),
]
NOT_FOUND = [
    ("par", "para"),
    ("gas", "un gasto"),
    ("pares", "una pared"),
    ("tres", "TR"),
    ("cv", "cves"),
    ("ABS", "absoluto"),
    ("H7", "H71"),
    ("5W30", "5W40"),
    ("frenos", "refrenos"),
    ("5W30", "15W30"),
    ("06A905161B", "06A 905 161 B"),
    ("anti-robo", "robo"),
]


@pytest.mark.parametrize(("text", "document"), FOUND)
def test_word_is_found_however_it_is_written(text: str, document: str) -> None:
    """AC-101."""
    (word,) = search_words(text)

    assert word.is_in(document)


@pytest.mark.parametrize(("text", "document"), NOT_FOUND)
def test_only_the_whole_word_or_its_beginning_counts(text: str, document: str) -> None:
    """AC-101: «par» no encuentra «para»."""
    (word,) = search_words(text)

    assert not word.is_in(document)


def test_long_references_have_few_forms() -> None:
    """Juntar de todas las maneras algo con muchas partes seria una consulta enorme."""
    (word,) = search_words("-".join("a1" * 20))

    assert len(word.forms) == 2


@pytest.mark.parametrize(
    ("text", "forms"),
    [("motor", ["motor"]), ("motores", ["motores", "motor"]), ("par", ["par", "pares", "pars"])],
)
def test_plural_that_begins_the_same_is_not_repeated(text: str, forms: list[str]) -> None:
    """Se buscaria dos veces, y pesaria el doble."""
    (word,) = search_words(text)

    assert [form.text for form in word.forms][:1] == forms[:1]
    assert set(forms) <= {form.text for form in word.forms}
    beginnings = [form for form in word.forms if form.is_beginning]
    repeated = [a for a in beginnings for b in word.forms if a != b and a.covers(b)]
    assert not repeated


def test_parts_too_far_away_are_not_a_word() -> None:
    (word,) = search_words("5W30")

    assert word.is_in("5W" + "." * 20 + "30")
    assert not word.is_in("5W" + "." * 21 + "30")
