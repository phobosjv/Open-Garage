"""Las dos fechas de un documento, sin base de datos (DOC-R017, AC-019, AC-220, TEST-R003)."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from app.contexts.documents.domain.dates import DateOutOfRangeError, ExpiresBeforeIssuedError
from app.contexts.documents.domain.document import (
    Document,
    DocumentChanges,
    DocumentKind,
    FileFormat,
    StoredFile,
)

NOW = datetime(2026, 12, 30, tzinfo=UTC)
FILE = StoredFile(
    id="fichero",
    content_hash="cd" * 32,
    relative_path="cd/cd/inventado.jpg",
    format=FileFormat.JPG,
    media_type="image/jpeg",
    size_bytes=1_000,
)
PASSED = date(2026, 3, 3)
NEXT = date(2027, 3, 3)
OUT_OF_RANGE = "Escribe una fecha entre 1900 y 2100"
BEFORE_ITS_DATE = "Caduca antes de la fecha del documento. Revisa las dos"


def _itv(**dates: date | None) -> Document:
    return Document.create(
        "taller-a",
        FILE,
        NOW,
        original_name="itv.jpg",
        title="ITV",
        kind=DocumentKind.OTHER,
        category_id="itv",
        vehicle_ids=["rojo"],
        **dates,  # type: ignore[typeddict-item]
    )


def test_a_document_keeps_both_dates() -> None:
    itv = _itv(issued_on=PASSED, expires_on=NEXT)

    assert (itv.issued_on, itv.expires_on) == (PASSED, NEXT)


def test_both_dates_are_optional() -> None:
    assert (_itv().issued_on, _itv().expires_on) == (None, None)
    assert _itv(expires_on=NEXT).expires_on == NEXT
    assert _itv(issued_on=PASSED).issued_on == PASSED


@pytest.mark.parametrize(
    ("issued_on", "expires_on"),
    [(PASSED, PASSED), (date(1900, 1, 1), date(2100, 12, 31))],
)
def test_it_may_expire_the_same_day_and_at_the_edges(issued_on: date, expires_on: date) -> None:
    itv = _itv(issued_on=issued_on, expires_on=expires_on)

    assert (itv.issued_on, itv.expires_on) == (issued_on, expires_on)


@pytest.mark.parametrize("field", ["issued_on", "expires_on"])
@pytest.mark.parametrize("day", [date(1899, 12, 31), date(2101, 1, 1)])
def test_a_date_outside_1900_to_2100_is_refused(field: str, day: date) -> None:
    with pytest.raises(DateOutOfRangeError) as refused:
        _itv(**{field: day})

    assert (refused.value.message, refused.value.details) == (OUT_OF_RANGE, {"fields": [field]})


def test_expiring_before_its_own_date_is_refused() -> None:
    with pytest.raises(ExpiresBeforeIssuedError) as refused:
        _itv(issued_on=NEXT, expires_on=PASSED)

    expected = (BEFORE_ITS_DATE, {"fields": ["expires_on"]})
    assert (refused.value.message, refused.value.details) == expected


@pytest.mark.parametrize(
    ("changes", "blamed"),
    [
        ({"issued_on": date(2028, 1, 1)}, "issued_on"),
        ({"expires_on": date(2025, 1, 1)}, "expires_on"),
        ({"issued_on": date(2028, 1, 1), "expires_on": date(2027, 1, 1)}, "expires_on"),
        ({"title": "ITV de 2026", "expires_on": date(2025, 1, 1)}, "expires_on"),
    ],
)
def test_a_change_that_does_not_fit_points_at_what_arrives(
    changes: DocumentChanges, blamed: str
) -> None:
    """Si solo llega una fecha, se compara con la otra que ya tenia (AC-220)."""
    itv = _itv(issued_on=PASSED, expires_on=NEXT)

    with pytest.raises(ExpiresBeforeIssuedError) as refused:
        itv.changed(changes)

    assert refused.value.details == {"fields": [blamed]}


def test_one_date_changes_and_empties_without_touching_the_other() -> None:
    itv = _itv(issued_on=PASSED, expires_on=NEXT)

    later = itv.changed({"expires_on": date(2028, 3, 3)})
    emptied = later.changed({"expires_on": None})

    assert (later.issued_on, later.expires_on) == (PASSED, date(2028, 3, 3))
    assert (emptied.issued_on, emptied.expires_on) == (PASSED, None)


def test_a_change_of_something_else_keeps_the_dates() -> None:
    itv = _itv(issued_on=PASSED, expires_on=NEXT)

    renamed = itv.changed({"title": "ITV del rojo"})

    assert (renamed.issued_on, renamed.expires_on) == (PASSED, NEXT)
