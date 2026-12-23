"""Consultar y cambiar el arbol de categorias, comun a todos los talleres (TAX-R003).

Para cambiarlo se lee entero dentro de la transaccion: nadie mas puede tocarlo mientras tanto.
"""

from __future__ import annotations

from collections.abc import Iterator

from app.contexts.taxonomy.domain.category import Category, CategoryTree, Destination
from app.contexts.taxonomy.ports.repositories import TaxonomyTransaction
from app.shared.audit import AuditEntry
from app.shared.clock import Clock
from app.shared.pagination import Page, PagedResult
from app.shared.principal import Principal, Role


class Categories:
    def __init__(self, write: TaxonomyTransaction, read: TaxonomyTransaction, clock: Clock) -> None:
        self._write = write
        self._read = read
        self._clock = clock

    def list_page(self, page: Page) -> PagedResult[Category]:
        with self._read() as store:
            return store.categories.list_page(page)

    def create(self, actor: Principal, name: str, parent_id: str | None) -> Category:
        actor.require_role(Role.ADMIN)
        with self._write() as store:
            category = CategoryTree(store.categories.list_all()).create(name, parent_id)
            store.categories.add(category)
            store.audit.record(self._entry("category.created", category.id, actor))
        return category

    def change(
        self,
        actor: Principal,
        category_id: str,
        name: str | None,
        destination: Destination | None,
    ) -> Category:
        """Con `None`, ese dato se queda como esta."""
        actor.require_role(Role.ADMIN)
        with self._write() as store:
            tree = CategoryTree(store.categories.list_all())
            before = tree.get(category_id)
            after = tree.change(category_id, name, destination)
            if after != before:
                store.categories.update(after)
            for action in _actions(before, after):
                store.audit.record(self._entry(action, category_id, actor))
        return after

    def delete(self, actor: Principal, category_id: str, replacement_id: str | None = None) -> None:
        """No dice si habia documentos que pasar: pueden ser de otros talleres (WKS-R005)."""
        actor.require_role(Role.ADMIN)
        with self._write() as store:
            tree = CategoryTree(store.categories.list_all())
            tree.ensure_deletable(category_id)
            if replacement_id is not None:
                tree.ensure_can_replace(category_id, replacement_id)
                store.documents.move(category_id, replacement_id)
            store.categories.delete(category_id)
            store.audit.record(self._entry("category.deleted", category_id, actor))

    def _entry(self, action: str, category_id: str, actor: Principal) -> AuditEntry:
        """Sin taller: el cambio afecta a toda la instalacion."""
        return AuditEntry(action, category_id, actor.account_id, None, self._clock())


def _actions(before: Category, after: Category) -> Iterator[str]:
    """Lo que ha cambiado de verdad: repetir un cambio no se anota."""
    if after.name != before.name:
        yield "category.renamed"
    if after.parent_id != before.parent_id:
        yield "category.moved"
