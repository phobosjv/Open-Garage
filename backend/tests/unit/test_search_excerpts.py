"""El trozo de texto que se ensena de cada pagina (AC-003 y AC-115)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.contexts.documents.domain.document import DocumentKind, FileFormat
from app.contexts.documents.domain.search import Fragment, ensure_possible_year, excerpt
from app.shared.errors import ValidationError
from app.shared.search import search_words

NOW = datetime(2026, 12, 24, 10, 0, tzinfo=UTC)
FILLER = "relleno " * 60


def _excerpt(text: str, wanted: str) -> list[tuple[str, bool]]:
    return [(each.text, each.is_match) for each in excerpt(text, search_words(wanted))]


def _together(text: str, wanted: str) -> str:
    return "".join(each.text for each in excerpt(text, search_words(wanted)))


def test_words_are_marked_in_a_short_text() -> None:
    assert _excerpt("El PAR de apriete\nde la culata: 90 Nm", "par culatas") == [
        ("El ", False),
        ("PAR", True),
        (" de apriete\nde la ", False),
        ("culata", True),
        (": 90 Nm", False),
    ]


def test_whole_text_can_be_the_word() -> None:
    assert _excerpt("Culata", "culata") == [("Culata", True)]


@pytest.mark.parametrize(
    ("text", "wanted", "marked"),
    [
        ("aceite 5W-30.", "5w30", "5W-30"),
        ("la presio\u0301n", "presion", "presión"),
        ("1900 cm³", "cm3", "cm³"),
        ("las inyecciones", "inyec", "inyecciones"),
    ],
)
def test_mark_covers_what_is_written(text: str, wanted: str, marked: str) -> None:
    assert [text for text, is_match in _excerpt(text, wanted) if is_match] == [marked]


def test_only_a_piece_of_a_long_text_is_shown() -> None:
    text = f"{FILLER}Aprieta la culata a 90 Nm. {FILLER}"

    first, match, last = _excerpt(text, "culata")

    assert (first[0][:9], last[0][-9:]) == ("…relleno ", " relleno…")
    assert match == ("culata", True)
    shown = _together(text, "culata")
    assert shown.strip("…") in text
    assert 180 < len(shown) <= 202


def test_piece_with_more_different_words_is_the_best() -> None:
    text = f"par par par {FILLER}El par de la culata {FILLER}par culata"

    assert "El par de la culata" in _together(text, "par culata")


def test_among_equals_the_first_piece_is_shown() -> None:
    text = f"uno culata {FILLER}dos culata"

    assert _together(text, "culata").startswith("uno culata")


@pytest.mark.parametrize(
    "text",
    ["a" * 500 + "-par-" + "b" * 500, "par " + "b" * 5_000, "b" * 5_000 + " par"],
)
def test_text_without_spaces_is_cut_anyway(text: str) -> None:
    shown = _together(text, "par")

    assert "par" in shown
    assert len(shown) <= 202


def test_endless_word_is_not_marked_whole() -> None:
    assert _excerpt("x" * 5_000, "xxxx") == [("x" * 100, True), ("x" * 100 + "…", False)]


def test_beginning_is_shown_when_nothing_can_be_marked() -> None:
    """Ha coincidido mas alla de lo que se lee de una pagina enorme."""
    assert _excerpt("Otra cosa", "culata") == [("Otra cosa", False)]
    assert _excerpt("", "culata") == []


def test_text_is_never_turned_into_html() -> None:
    """AC-115."""
    text = "<script>alert('culata')</script> & <b>par</b>"

    assert _together(text, "culata") == text


def test_text_does_not_appear_in_a_log() -> None:
    assert "culata" not in repr(Fragment("culata", is_match=True))


def test_every_kind_has_a_name() -> None:
    assert {kind.label for kind in DocumentKind} == {
        *("Manual", "Esquema", "Despiece", "Guía", "Ficha técnica", "Boletín", "Factura"),
        *("Foto", "Otro"),
    }


def test_photos_and_plain_texts_have_no_pages() -> None:
    """AC-107."""
    without_pages = {each for each in FileFormat if not each.has_pages}

    assert without_pages == {FileFormat.JPG, FileFormat.PNG, FileFormat.WEBP, FileFormat.TXT}


def test_year_must_be_possible() -> None:
    for year in (1950, 2027):
        ensure_possible_year(year, NOW)
    for year in (1949, 2028):
        with pytest.raises(ValidationError, match=r"^El año debe estar entre 1950 y 2027$") as no:
            ensure_possible_year(year, NOW)
        assert no.value.details == {"fields": ["year"]}
