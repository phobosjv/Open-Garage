"""`audit_log`, para el registro de administracion. Solo se lee (SYS-R009).

Los nombres los dan los demas contextos, en la misma sesion: los une container_ops.py
(ARCH-R002).
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping
from contextlib import AbstractContextManager
from dataclasses import dataclass

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.contexts.ops.domain.admin_actions import ACCOUNT_RESET, LoggedAction
from app.contexts.ops.ports.admin_actions import (
    AccountNames,
    AdminActions,
    AdminLogReading,
    CategoryNames,
    ModelTitles,
    WorkshopNames,
)
from app.platform.audit import AuditLogRow
from app.platform.db import fetch_page, store_transaction
from app.shared.pagination import Page, PagedResult


class SqlAdminActions:
    def __init__(self, db: Session) -> None:
        self._db = db

    def page(
        self, actions: Collection[str], admin_workshops: Mapping[str, str], page: Page
    ) -> PagedResult[LoggedAction]:
        row = AuditLogRow
        others = [each for each in actions if each != ACCOUNT_RESET]
        shown: list[sa.ColumnElement[bool]] = [row.action.in_(others)]
        if ACCOUNT_RESET in actions:
            reset = row.action == ACCOUNT_RESET
            shown.append(sa.and_(reset, _not_in_own_workshop(admin_workshops)))
        newest = (row.occurred_at.desc(), row.id.desc())
        query = sa.select(row).where(sa.or_(*shown)).order_by(*newest)
        return fetch_page(self._db, query, page, _logged)


def _not_in_own_workshop(admin_workshops: Mapping[str, str]) -> sa.ColumnElement[bool]:
    """El servidor, o un `admin` en otro taller. Un responsable solo restablece en el suyo."""
    row = AuditLogRow
    elsewhere = [
        sa.and_(row.actor_account_id == account_id, row.workshop_id != workshop_id)
        for account_id, workshop_id in admin_workshops.items()
    ]
    return sa.or_(row.actor_account_id.is_(None), *elsewhere)


def _logged(row: AuditLogRow) -> LoggedAction:
    return LoggedAction(
        id=row.id,
        action=row.action,
        target_id=row.target_id,
        actor_account_id=row.actor_account_id,
        workshop_id=row.workshop_id,
        occurred_at=row.occurred_at,
    )


@dataclass(frozen=True)
class OtherNames:
    """Lo que dan los demas contextos. Los une container_ops.py."""

    workshops: WorkshopNames
    accounts: AccountNames
    categories: CategoryNames
    models: ModelTitles


class SqlAdminLogStore:
    def __init__(self, db: Session, names: OtherNames) -> None:
        self.actions: AdminActions = SqlAdminActions(db)
        self.workshops: WorkshopNames = names.workshops
        self.accounts: AccountNames = names.accounts
        self.categories: CategoryNames = names.categories
        self.models: ModelTitles = names.models


def admin_log_reading(
    open_session: Callable[[], AbstractContextManager[Session]],
    names_of: Callable[[Session], OtherNames],
) -> AdminLogReading:
    """Aqui no se puede importar nada de otro contexto (ARCH-R002)."""
    return store_transaction(open_session, lambda db: SqlAdminLogStore(db, names_of(db)))
