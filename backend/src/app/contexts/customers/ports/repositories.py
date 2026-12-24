"""Lo que `customers` necesita guardar y como lo pide (ARCH-R003)."""

from __future__ import annotations

from collections.abc import Callable, Collection
from contextlib import AbstractContextManager
from typing import Protocol

from app.contexts.customers.domain.customer import Customer
from app.shared.audit import AuditLog
from app.shared.pagination import Page, PagedResult
from app.shared.search import SearchWord


class CustomerRepository(Protocol):
    """`update` y `delete` lanzan NotFoundError si no existe o es de otro taller."""

    def list_page(self, workshop_id: str, page: Page) -> PagedResult[Customer]:
        """Por nombre, sin distinguir mayusculas ni tildes."""

    def search(
        self, workshop_id: str, words: Collection[SearchWord], page: Page
    ) -> PagedResult[Customer]:
        """En el mismo orden."""

    def get(self, workshop_id: str, customer_id: str) -> Customer | None: ...
    def add(self, customer: Customer) -> None: ...
    def update(self, customer: Customer) -> None: ...
    def delete(self, workshop_id: str, customer_id: str) -> None:
        """Antes hay que soltar sus coches: la base de datos no deja que se queden sin el."""


class CustomerVehicles(Protocol):
    """Los coches de un cliente. Son de `vehicles`: aqui solo se sueltan (ARCH-R002)."""

    def release(self, workshop_id: str, customer_id: str) -> None:
        """Los deja sin cliente, tambien los archivados (CUS-R006)."""


class CustomersStore(Protocol):
    """Todo dentro de una misma transaccion (DATA-R009)."""

    customers: CustomerRepository
    vehicles: CustomerVehicles
    audit: AuditLog


CustomersTransaction = Callable[[], AbstractContextManager[CustomersStore]]
