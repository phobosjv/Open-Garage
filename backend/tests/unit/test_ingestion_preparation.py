"""El texto de un documento y como se resume su preparacion (TEST-R003)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.contexts.documents.domain.preparation import (
    Engine,
    PageText,
    Preparation,
    PreparationResult,
    PreparationState,
    PreparedText,
    TextOrigin,
    TextSource,
)

NOW = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
SOURCE = TextSource(TextOrigin.NATIVE, Engine("pdftotext", "25.03"), NOW)


@pytest.mark.parametrize(
    ("texts", "expected"), [([], False), (["", ""], False), (["", "culata"], True)]
)
def test_document_has_text_if_any_page_has(texts: list[str], expected: bool) -> None:
    pages = [
        PageText(position=number, text=text, source=SOURCE) for number, text in enumerate(texts, 1)
    ]

    assert PreparedText(pages=pages).has_text is expected


def test_text_is_not_shown_in_records() -> None:
    """AC-213."""
    page = PageText(position=1, text="Factura de Zutano", source=SOURCE)

    assert "Zutano" not in repr(PreparedText(pages=[page]))


@pytest.mark.parametrize(
    ("state", "result", "expected"),
    [
        (PreparationState.READY, PreparationResult(), False),
        (PreparationState.READY, PreparationResult(is_partial=True), True),
        # Ha terminado sin leerlas: el OCR esta desactivado.
        (PreparationState.READY, PreparationResult(has_unread_pages=True), True),
        (PreparationState.PENDING, PreparationResult(has_unread_pages=True), False),
        (PreparationState.PENDING, PreparationResult(is_partial=True), False),
        (PreparationState.FAILED, PreparationResult(is_partial=True), False),
    ],
)
def test_text_is_only_missing_once_finished(
    state: PreparationState, result: PreparationResult, expected: bool
) -> None:
    """AC-107, AC-108 y AC-302."""
    assert Preparation.of(state, None, result).is_partial is expected


def test_preparation_tells_what_there_is() -> None:
    result = PreparationResult(has_text=True, has_pdf=True)

    preparation = Preparation.of(PreparationState.PENDING, "storage_full", result)

    assert preparation == Preparation(
        state=PreparationState.PENDING,
        reason="storage_full",
        has_text=True,
        is_partial=False,
        has_pdf=True,
    )
