"""Repositorio de `taxonomy` sobre SQLite. Devuelve entidades de dominio (ARCH-R007).

La ruta de cada categoria (`motor/distribucion`) solo existe aqui. Sirve para ordenar el arbol,
para que no se repita un nombre en el mismo lugar y para encontrar todo lo que cuelga de ella.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import asdict

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession

from app.contexts.taxonomy.adapters.tables import CategoryRow
from app.contexts.taxonomy.domain.category import (
    Category,
    CategoryNameTakenError,
    CategoryNotFoundError,
)
from app.contexts.taxonomy.ports.repositories import (
    CategoryRepository,
    TaxonomyStore,
    TaxonomyTransaction,
)
from app.platform.audit import SqlAuditLog
from app.platform.db import fetch_page
from app.shared.audit import AuditLog
from app.shared.errors import ConflictError
from app.shared.pagination import Page, PagedResult


@contextmanager
def _rejection(reason: str, error: ConflictError) -> Iterator[None]:
    """La ultima palabra la tiene la base de datos: aqui solo se traduce su rechazo."""
    try:
        yield
    except IntegrityError as rejection:
        # SQLite solo dice que restriccion ha fallado en el texto del error.
        if str(rejection.orig) != reason:
            raise
        raise error from rejection


def _name_is_free() -> AbstractContextManager[None]:
    return _rejection("UNIQUE constraint failed: category.path", CategoryNameTakenError("name"))


def _is_unused() -> AbstractContextManager[None]:
    error = ConflictError("No se puede borrar: la categoría se está usando")
    return _rejection("FOREIGN KEY constraint failed", error)


def _to_category(row: CategoryRow) -> Category:
    return Category(id=row.id, name=row.name, parent_id=row.parent_id, is_system=row.is_system)


def _to_values(category: Category, path: str) -> dict[str, object]:
    return {**asdict(category), "slug": category.slug, "path": path}


class SqlCategoryRepository:
    def __init__(self, db: DbSession) -> None:
        self._db = db

    def list_page(self, page: Page) -> PagedResult[Category]:
        # El guion va antes que la barra: «motor-electrico» se meteria entre «motor» y
        # «motor/distribucion». El espacio va antes que los dos.
        in_tree_order = sa.func.replace(CategoryRow.path, "/", " ")
        query = sa.select(CategoryRow).order_by(in_tree_order)
        return fetch_page(self._db, query, page, _to_category)

    def list_all(self) -> Sequence[Category]:
        return [_to_category(row) for row in self._db.scalars(sa.select(CategoryRow))]

    def add(self, category: Category) -> None:
        values = _to_values(category, self._path_for(category))
        with _name_is_free():
            self._db.execute(sa.insert(CategoryRow).values(**values))

    def update(self, category: Category) -> None:
        old_path, new_path = self._saved_path(category.id), self._path_for(category)
        query = sa.update(CategoryRow).where(CategoryRow.id == category.id)
        with _name_is_free():
            self._db.execute(query.values(**_to_values(category, new_path)))
        self._move_below(old_path, new_path)

    def delete(self, category_id: str) -> None:
        query = sa.delete(CategoryRow).where(CategoryRow.id == category_id)
        with _is_unused():
            deleted = self._db.scalar(query.returning(CategoryRow.id))
        if deleted is None:
            raise CategoryNotFoundError

    def _move_below(self, old_path: str, new_path: str) -> None:
        """No puede chocar con otra: si `new_path` estaba libre, tambien lo que cuelga de ella."""
        below = CategoryRow.path.startswith(f"{old_path}/", autoescape=True)
        rest = sa.func.substr(CategoryRow.path, len(old_path) + 1)
        self._db.execute(sa.update(CategoryRow).where(below).values(path=new_path + rest))

    def _path_for(self, category: Category) -> str:
        """La que le corresponde por su nombre y su lugar."""
        if category.parent_id is None:
            return category.slug
        return f"{self._saved_path(category.parent_id)}/{category.slug}"

    def _saved_path(self, category_id: str) -> str:
        path = self._db.scalar(sa.select(CategoryRow.path).where(CategoryRow.id == category_id))
        if path is None:
            raise CategoryNotFoundError
        return path


class SqlTaxonomyStore:
    def __init__(self, db: DbSession) -> None:
        self.categories: CategoryRepository = SqlCategoryRepository(db)
        self.audit: AuditLog = SqlAuditLog(db)


def taxonomy_transaction(
    open_session: Callable[[], AbstractContextManager[DbSession]],
) -> TaxonomyTransaction:
    """De `open_session` depende que sirva para escribir o solo para leer."""

    @contextmanager
    def transaction() -> Iterator[TaxonomyStore]:
        with open_session() as db:
            yield SqlTaxonomyStore(db)

    return transaction
