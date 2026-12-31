"""Repositorio de `taxonomy` sobre SQLite. Devuelve entidades de dominio (ARCH-R007).

La ruta de cada categoria (`motor/distribucion`) solo existe aqui. Sirve para ordenar el arbol,
para que no se repita un nombre en el mismo lugar y para encontrar todo lo que cuelga de ella.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import asdict

import sqlalchemy as sa
from sqlalchemy.orm import Session as DbSession

from app.contexts.taxonomy.adapters.tables import CategoryRow
from app.contexts.taxonomy.domain.category import (
    Category,
    CategoryNameTakenError,
    CategoryNotFoundError,
)
from app.contexts.taxonomy.ports.repositories import (
    CategoryDocuments,
    CategoryRepository,
    TaxonomyTransaction,
)
from app.platform.audit import SqlAuditLog
from app.platform.db import fetch_page, rejection_as, store_transaction
from app.shared.audit import AuditLog
from app.shared.errors import ConflictError
from app.shared.pagination import Page, PagedResult
from app.shared.search import SearchWord


def _name_is_free() -> AbstractContextManager[None]:
    return rejection_as(CategoryNameTakenError("name"), "UNIQUE constraint failed: category.path")


def _is_unused() -> AbstractContextManager[None]:
    """Las subcategorias ya las ha descartado el dominio, asi que solo quedan los documentos."""
    error = ConflictError(
        "Hay documentos en esta categoría. Elige otra para ellos antes de borrarla",
        {"fields": ["replacement_id"]},
    )
    return rejection_as(error, "FOREIGN KEY constraint failed")


def _is_below(path: str) -> sa.ColumnElement[bool]:
    return CategoryRow.path.startswith(f"{path}/", autoescape=True)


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
        rest = sa.func.substr(CategoryRow.path, len(old_path) + 1)
        self._db.execute(
            sa.update(CategoryRow).where(_is_below(old_path)).values(path=new_path + rest)
        )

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


class SqlCategoryBranch:
    """Cumple el puerto `CategoryBranch` de `documents`. Los une `container.py` (ARCH-R002)."""

    def __init__(self, db: DbSession) -> None:
        self._db = db

    def ids(self, category_id: str) -> Sequence[str]:
        path = self._db.scalar(sa.select(CategoryRow.path).where(CategoryRow.id == category_id))
        if path is None:
            return []
        branch = sa.or_(CategoryRow.id == category_id, _is_below(path))
        return self._db.scalars(sa.select(CategoryRow.id).where(branch)).all()

    def parents(self) -> Mapping[str, str | None]:
        return dict(self._db.execute(sa.select(CategoryRow.id, CategoryRow.parent_id)).all())


class SqlCategoryNames:
    """Cumple el puerto `CategoryNames` de `documents`, y el de `ops`. Son pocas: se miran todas."""

    def __init__(self, db: DbSession) -> None:
        self._db = db

    def named(self, word: SearchWord) -> Sequence[str]:
        row = CategoryRow
        categories = self._db.execute(sa.select(row.id, row.name, row.path)).all()
        named = [f"{each.path}/" for each in categories if word.is_in(each.name)]
        return [each.id for each in categories if f"{each.path}/".startswith(tuple(named))]

    def of(self, category_ids: Collection[str]) -> Mapping[str, str]:
        """Su nombre de ahora, para el registro de administracion (SYS-R008)."""
        row = CategoryRow
        query = sa.select(row.id, row.name).where(row.id.in_(category_ids))
        return dict(self._db.execute(query).all())


class SqlTaxonomyStore:
    def __init__(self, db: DbSession, documents: CategoryDocuments) -> None:
        self.categories: CategoryRepository = SqlCategoryRepository(db)
        self.documents = documents
        self.audit: AuditLog = SqlAuditLog(db)


def taxonomy_transaction(
    open_session: Callable[[], AbstractContextManager[DbSession]],
    documents_of: Callable[[DbSession], CategoryDocuments],
) -> TaxonomyTransaction:
    """Los documentos los pone `container.py`: este contexto no puede importarlos (ARCH-R002)."""
    return store_transaction(open_session, lambda db: SqlTaxonomyStore(db, documents_of(db)))
