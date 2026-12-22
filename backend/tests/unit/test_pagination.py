"""Paginacion (API-R004)."""

from __future__ import annotations

import pytest

from app.shared.errors import ValidationError
from app.shared.pagination import MAX_OFFSET, Page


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


@pytest.mark.parametrize("offset", [0, MAX_OFFSET])
def test_page_accepts_the_agreed_offsets(offset: int) -> None:
    assert Page(offset=offset).offset == offset


def test_page_with_a_huge_offset_is_rejected() -> None:
    """SQLite no admite cualquier numero: seria un error del servidor."""
    with pytest.raises(ValidationError) as rejected:
        Page(offset=MAX_OFFSET + 1)

    assert rejected.value.details == {"fields": ["offset"]}


def test_page_with_negative_offset_is_rejected() -> None:
    with pytest.raises(ValidationError) as rejected:
        Page(offset=-1)

    assert rejected.value.details == {"fields": ["offset"]}
