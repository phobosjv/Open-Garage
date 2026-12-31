"""Lo que lee el registro de administracion: `audit_log` y los nombres de ahora (SYS-R008).

Los nombres los da cada contexto con un adaptador suyo, en la misma sesion de lectura. Los une
container_ops.py (ARCH-R002).
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping
from contextlib import AbstractContextManager
from typing import Protocol

from app.contexts.ops.domain.admin_actions import LoggedAction
from app.shared.pagination import Page, PagedResult


class AdminActions(Protocol):
    """Lee `audit_log`. No escribe nunca (SYS-R009)."""

    def page(
        self, actions: Collection[str], admin_workshops: Mapping[str, str], page: Page
    ) -> PagedResult[LoggedAction]:
        """Las de esas acciones, la mas reciente primero.

        `account.password_reset` solo si lo hizo el servidor, o un `admin` de `admin_workshops` en
        otro taller que el suyo: en el suyo hace de responsable. `total` lo tiene en cuenta.
        """


class WorkshopNames(Protocol):
    """Lo cumple `identity`."""

    def of(self, workshop_ids: Collection[str]) -> Mapping[str, str]:
        """Los que existen, con su nombre de ahora."""

    def admin_workshops(self) -> Mapping[str, str]:
        """Cada cuenta `admin`, con su taller."""


class AccountNames(Protocol):
    """Lo cumple `identity`."""

    def of(self, account_ids: Collection[str]) -> Mapping[str, str]:
        """Las que existen, con su usuario, tambien las desactivadas."""


class CategoryNames(Protocol):
    """Lo cumple `taxonomy`."""

    def of(self, category_ids: Collection[str]) -> Mapping[str, str]:
        """Las que existen, con su nombre de ahora."""


class ModelTitles(Protocol):
    """Lo cumple `vehicles`."""

    def of(self, model_ids: Collection[str]) -> Mapping[str, str]:
        """Los que existen, como en la lista de modelos: «SEAT Ibiza, 1999 a 2002»."""


class AdminLogStore(Protocol):
    actions: AdminActions
    workshops: WorkshopNames
    accounts: AccountNames
    categories: CategoryNames
    models: ModelTitles


AdminLogReading = Callable[[], AbstractContextManager[AdminLogStore]]
