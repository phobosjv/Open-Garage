"""Que texto sirve, como se parte y hasta donde se guarda (TEST-R003)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.contexts.documents.domain.preparation import (
    MAX_TEXT_BYTES,
    PageText,
    PreparedText,
    TextOrigin,
    TextSource,
    is_usable,
)
from app.shared.programs import Engine

NOW = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
SOURCE = TextSource(TextOrigin.NATIVE, Engine("pdftotext", "25.03.0"), NOW)
USEFUL = "Apriete de la culata: 90 Nm"
LETTERS = "a" * 20


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (USEFUL, True),
        ("válvula de admisión del cigüeñal", True),
        ("", False),
        (" \n\f ", False),
        ("a" * 19, False),
        (LETTERS, True),
        ("a b " * 10, True),
        # Un esquema: pocas palabras y muchas rayas.
        ("F12 - - - " * 6, False),
        # Letras sin traducir: cada tipo de letra se inventa las suyas.
        ("\ue001\ue002\ue003" * 20, False),
        (LETTERS + "\ue001" * 2, True),
        (LETTERS + "\ue001" * 3, False),
        (LETTERS + "\ufffd" * 3, False),
        (LETTERS + "\x01" * 3, False),
        (LETTERS + "\U000f0001" * 3, False),
        (LETTERS + "°±²" * 5, True),
    ],
)
def test_page_is_usable_if_it_has_enough_readable_text(text: str, expected: bool) -> None:
    """AC-106: con menos, pasa por el OCR (ING-R002)."""
    assert is_usable(text) is expected


def test_only_pages_without_text_wait_for_the_ocr() -> None:
    """AC-003."""
    result = PreparedText.of_pages([f"\n{USEFUL}\n\n", "Pág. 2", ""], SOURCE)

    assert result == PreparedText(
        pages=[
            PageText(position=1, text=USEFUL, source=SOURCE),
            PageText(position=2),
            PageText(position=3),
        ]
    )
    assert result.has_unread_pages


def test_document_with_all_its_text_waits_for_nothing() -> None:
    result = PreparedText.of_pages([USEFUL], SOURCE, is_partial=True)

    assert not result.has_unread_pages
    assert result.is_partial


def test_meaningless_signs_are_not_kept() -> None:
    """Los puntos de una lista de Word son letras inventadas por su tipo de letra."""
    result = PreparedText.of_pages([f"\uf0b7 {USEFUL}\n\uf0b7 {USEFUL}"], SOURCE)

    assert result.pages[0].text == f"{USEFUL}\n {USEFUL}"


def test_text_is_kept_up_to_the_limit() -> None:
    """AC-107. Cuenta lo que ocupa, no las letras: una eñe son dos."""
    half = "ñ" * (MAX_TEXT_BYTES // 4)

    within = PreparedText.of_pages([half, half], SOURCE)
    beyond = PreparedText.of_pages([half, half, LETTERS, half], SOURCE)

    assert (len(within.pages), within.is_partial) == (2, False)
    assert (len(beyond.pages), beyond.is_partial) == (2, True)


def test_plain_text_is_split_without_losing_anything() -> None:
    """AC-005."""
    text = "\n".join(f"Paso {number}: aflojar el tornillo." for number in range(1, 501)) + "\n\n"

    pages = PreparedText.of_text(text, SOURCE).pages

    assert "".join(page.text for page in pages) == text
    assert [page.position for page in pages] == list(range(1, len(pages) + 1))
    assert all(2_900 < len(page.text) <= 3_000 for page in pages[:-1])
    # Ninguna palabra queda partida.
    assert all(page.text[-1] in "\n " for page in pages)
    assert all(page.source == SOURCE for page in pages)


@pytest.mark.parametrize("length", [1, 2_999, 3_000, 3_001, 6_000, 6_001])
def test_plain_text_without_spaces_is_split_too(length: int) -> None:
    pages = PreparedText.of_text("x" * length, SOURCE).pages

    assert "".join(page.text for page in pages) == "x" * length
    assert max(len(page.text) for page in pages) <= 3_000
    assert len(pages) == -(-length // 3_000)


@pytest.mark.parametrize("text", ["", " \r\n\t"])
def test_plain_text_without_words_has_no_text(text: str) -> None:
    result = PreparedText.of_text(text, SOURCE, is_partial=True)

    assert (list(result.pages), result.has_text, result.is_partial) == ([], False, True)


def test_short_plain_text_does_not_need_the_ocr() -> None:
    result = PreparedText.of_text("90 Nm", SOURCE)

    assert result == PreparedText(pages=[PageText(position=1, text="90 Nm", source=SOURCE)])
    assert not result.has_unread_pages


def test_photo_is_a_page_without_text() -> None:
    result = PreparedText.of_photo()

    assert result == PreparedText(pages=[PageText(position=1)])
    assert result.has_unread_pages
