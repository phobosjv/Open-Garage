"""Paginacion (API-R004)."""

from __future__ import annotations

import pytest

from app.shared.errors import ValidationError
from app.shared.pagination import Page


def test_page_without_arguments_uses_the_agreed_defaults() -> None:
    """AC-109."""
    assert (Page().limit, Page().offset) == (50, 0)


@pytest.mark.parametrize("limit", [1, 100])
def test_page_accepts_the_agreed_limits(limit: int) -> None:
    assert Page(limit=limit).limit == limit


@pytest.mark.parametrize("limit", [-1, 0, 101])
def test_page_out_of_limits_is_rejected(limit: int) -> None:
    """Con -1, SQLite devolveria la coleccion entera."""
    with pytest.raises(ValidationError) as rejected:
        Page(limit=limit)

    assert rejected.value.details == {"fields": ["limit"]}


def test_page_with_negative_offset_is_rejected() -> None:
    with pytest.raises(ValidationError) as rejected:
        Page(offset=-1)

    assert rejected.value.details == {"fields": ["offset"]}
