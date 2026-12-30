"""Cuando avisa un documento de que caduca, sin BD ni red (DOC-R018, TEST-R003)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.contexts.documents.domain.dates import (
    NOTICE_DAYS,
    ExpiryNotice,
    last_noticed_day,
    listed_notice,
    notice_for,
)

TODAY = date(2027, 3, 3)


def days(offset: int) -> date:
    return TODAY + timedelta(days=offset)


def test_the_window_is_thirty_days() -> None:
    assert NOTICE_DAYS == 30
    assert last_noticed_day(TODAY) == date(2027, 4, 2)


@pytest.mark.parametrize(
    ("expires_on", "expected"),
    [
        (days(-400), ExpiryNotice.EXPIRED),
        (days(-1), ExpiryNotice.EXPIRED),
        (days(0), ExpiryNotice.SOON),
        (days(1), ExpiryNotice.SOON),
        (days(30), ExpiryNotice.SOON),
        (days(31), None),
        (None, None),
    ],
    ids=["hace mas de un ano", "ayer", "hoy", "manana", "en 30 dias", "en 31 dias", "nunca"],
)
def test_what_it_says(expires_on: date | None, expected: ExpiryNotice | None) -> None:
    """Lo que caduca hoy aun vale: avisa como pronto."""
    assert notice_for(expires_on, TODAY) == expected


def test_one_in_the_list_always_warns() -> None:
    assert listed_notice(days(-1), TODAY) is ExpiryNotice.EXPIRED
    assert listed_notice(days(30), TODAY) is ExpiryNotice.SOON


@pytest.mark.parametrize("expires_on", [days(31), None], ids=["lejos", "nunca"])
def test_one_that_does_not_warn_cannot_be_in_the_list(expires_on: date | None) -> None:
    """Seria un fallo de la consulta, no algo que haya hecho quien la usa."""
    with pytest.raises(ValueError, match="no debia estar en la lista"):
        listed_notice(expires_on, TODAY)


def test_the_notices_are_written_as_the_api_says() -> None:
    assert [notice.value for notice in ExpiryNotice] == ["expired", "soon"]
