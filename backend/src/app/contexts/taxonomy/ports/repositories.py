"""Lo que `taxonomy` necesita guardar y como lo pide (ARCH-R003)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from typing import Protocol

from app.contexts.taxonomy.domain.category import Category
from app.shared.audit import AuditLog
from app.shared.pagination import Page, PagedResult


class CategoryRepository(Protocol):
    """`add` y `update` lanzan ConflictError si el nombre esta ocupado en ese lugar."""

    def list_page(self, page: Page) -> PagedResult[Category]:
        """En el orden del arbol: cada categoria seguida de sus subcategorias."""

    def list_all(self) -> Sequence[Category]:
        """Solo para modificar el arbol: la API no lo devuelve sin paginar (API-R004)."""

    def add(self, category: Category) -> None: ...
    def update(self, category: Category) -> None: ...

    def delete(self, category_id: str) -> None:
        """Lanza ConflictError si algo la usa todavia."""


class TaxonomyStore(Protocol):
    """El repositorio y el registro dentro de una misma transaccion (DATA-R009)."""

    categories: CategoryRepository
    audit: AuditLog


TaxonomyTransaction = Callable[[], AbstractContextManager[TaxonomyStore]]
