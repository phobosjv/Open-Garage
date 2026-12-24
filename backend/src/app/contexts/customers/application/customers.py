"""Los clientes del taller de quien los pide. El taller sale siempre de la sesion (WKS-R002)."""

from __future__ import annotations

from typing import Unpack

from app.contexts.customers.domain.customer import (
    Customer,
    CustomerChanges,
    CustomerNotFoundError,
    NewCustomer,
)
from app.contexts.customers.ports.repositories import CustomersStore, CustomersTransaction
from app.shared.audit import AuditEntry
from app.shared.clock import Clock
from app.shared.pagination import Page, PagedResult
from app.shared.principal import Principal, Role
from app.shared.search import search_words


class Customers:
    def __init__(
        self, write: CustomersTransaction, read: CustomersTransaction, clock: Clock
    ) -> None:
        self._write = write
        self._read = read
        self._clock = clock

    def list_page(self, actor: Principal, page: Page) -> PagedResult[Customer]:
        with self._read() as store:
            return store.customers.list_page(actor.workshop_id, page)

    def search(self, actor: Principal, text: str, page: Page) -> PagedResult[Customer]:
        words = search_words(text)
        with self._read() as store:
            return store.customers.search(actor.workshop_id, words, page)

    def get(self, actor: Principal, customer_id: str) -> Customer:
        with self._read() as store:
            return _existing(store, actor, customer_id)

    def create(self, actor: Principal, **data: Unpack[NewCustomer]) -> Customer:
        customer = Customer.create(actor.workshop_id, self._clock(), **data)
        with self._write() as store:
            store.customers.add(customer)
        return customer

    def change(self, actor: Principal, customer_id: str, changes: CustomerChanges) -> Customer:
        with self._write() as store:
            customer = _existing(store, actor, customer_id).changed(changes)
            store.customers.update(customer)
        return customer

    def delete(self, actor: Principal, customer_id: str) -> None:
        """Para siempre. Sus coches se quedan en el taller, sin cliente (CUS-R006)."""
        actor.require_role(Role.OWNER, Role.ADMIN)
        workshop_id = actor.workshop_id
        with self._write() as store:
            store.vehicles.release(workshop_id, customer_id)
            store.customers.delete(workshop_id, customer_id)
            store.audit.record(
                AuditEntry(
                    "customer.deleted", customer_id, actor.account_id, workshop_id, self._clock()
                )
            )


def _existing(store: CustomersStore, actor: Principal, customer_id: str) -> Customer:
    customer = store.customers.get(actor.workshop_id, customer_id)
    if customer is None:
        raise CustomerNotFoundError
    return customer
