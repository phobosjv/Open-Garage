"""Paginacion comun a todas las colecciones (API-R004)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.shared.errors import ValidationError

DEFAULT_LIMIT = 50
MAX_LIMIT = 100
# SQLite falla con un numero que no le cabe. Ninguna coleccion se acerca a este.
MAX_OFFSET = 1_000_000


@dataclass(frozen=True)
class Page:
    limit: int = DEFAULT_LIMIT
    offset: int = 0

    def __post_init__(self) -> None:
        # Para SQLite, un limite negativo significa que no hay limite.
        if not 1 <= self.limit <= MAX_LIMIT:
            raise ValidationError(
                f"El límite debe estar entre 1 y {MAX_LIMIT}", {"fields": ["limit"]}
            )
        if not 0 <= self.offset <= MAX_OFFSET:
            raise ValidationError(
                f"El inicio debe estar entre 0 y {MAX_OFFSET}", {"fields": ["offset"]}
            )


@dataclass(frozen=True)
class PagedResult[T]:
    items: Sequence[T]
    total: int
