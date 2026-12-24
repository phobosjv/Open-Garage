"""Repositorio de `customers` sobre SQLite. Toda consulta lleva el taller (WKS-R003)."""

from __future__ import annotations

from collections.abc import Callable, Collection
from contextlib import AbstractContextManager
from dataclasses import asdict

import sqlalchemy as sa
from sqlalchemy.orm import Session as DbSession

from app.contexts.customers.adapters.tables import CustomerRow
from app.contexts.customers.domain.customer import Customer, CustomerNotFoundError
from app.contexts.customers.ports.repositories import (
    CustomerRepository,
    CustomersTransaction,
    CustomerVehicles,
)
from app.platform.audit import SqlAuditLog
from app.platform.db import fetch_page, store_transaction
from app.shared.audit import AuditLog
from app.shared.pagination import Page, PagedResult
from app.shared.search import SearchWord, mention_all
from app.shared.text import plain


def _to_customer(row: CustomerRow) -> Customer:
    return Customer(
        id=row.id,
        workshop_id=row.workshop_id,
        name=row.name,
        phone=row.phone,
        notes=row.notes,
        created_at=row.created_at,
    )


def _to_values(customer: Customer) -> dict[str, object]:
    return {**asdict(customer), "name_key": plain(customer.name)}


def _is(workshop_id: str, customer_id: str) -> sa.ColumnElement[bool]:
    return sa.and_(CustomerRow.workshop_id == workshop_id, CustomerRow.id == customer_id)


def _sorted_from(workshop_id: str) -> sa.Select[CustomerRow]:
    """Dos clientes se pueden llamar igual: sin el identificador habria empates."""
    row = CustomerRow
    query = sa.select(row).where(row.workshop_id == workshop_id)
    return query.order_by(row.name_key, row.name, row.id)


class SqlCustomerRepository:
    def __init__(self, db: DbSession) -> None:
        self._db = db

    def list_page(self, workshop_id: str, page: Page) -> PagedResult[Customer]:
        return fetch_page(self._db, _sorted_from(workshop_id), page, _to_customer)

    def search(
        self, workshop_id: str, words: Collection[SearchWord], page: Page
    ) -> PagedResult[Customer]:
        """Se miran todos los del taller. Otra copia habria que borrarla con ellos (DATA-R014)."""
        rows = self._db.scalars(_sorted_from(workshop_id))
        found = [row for row in rows if mention_all((row.name, row.phone, row.notes), words)]
        shown = found[page.offset : page.offset + page.limit]
        return PagedResult([_to_customer(row) for row in shown], len(found))

    def get(self, workshop_id: str, customer_id: str) -> Customer | None:
        row = self._db.scalar(sa.select(CustomerRow).where(_is(workshop_id, customer_id)))
        return None if row is None else _to_customer(row)

    def add(self, customer: Customer) -> None:
        self._db.execute(sa.insert(CustomerRow).values(**_to_values(customer)))

    def update(self, customer: Customer) -> None:
        query = sa.update(CustomerRow).where(_is(customer.workshop_id, customer.id))
        returning = query.values(**_to_values(customer)).returning(CustomerRow.id)
        if self._db.scalar(returning) is None:
            raise CustomerNotFoundError

    def delete(self, workshop_id: str, customer_id: str) -> None:
        query = sa.delete(CustomerRow).where(_is(workshop_id, customer_id))
        if self._db.scalar(query.returning(CustomerRow.id)) is None:
            raise CustomerNotFoundError


class SqlCustomersStore:
    def __init__(self, db: DbSession, vehicles: CustomerVehicles) -> None:
        self.customers: CustomerRepository = SqlCustomerRepository(db)
        self.vehicles = vehicles
        self.audit: AuditLog = SqlAuditLog(db)


def customers_transaction(
    open_session: Callable[[], AbstractContextManager[DbSession]],
    vehicles_of: Callable[[DbSession], CustomerVehicles],
) -> CustomersTransaction:
    """Los coches los pone `container.py`: este contexto no puede importarlos (ARCH-R002)."""
    return store_transaction(open_session, lambda db: SqlCustomersStore(db, vehicles_of(db)))
