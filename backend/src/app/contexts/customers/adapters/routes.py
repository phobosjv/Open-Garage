"""Rutas de los clientes del taller.

Cuelgan de `protected_router`, que exige la sesion. De ella sale el taller (WKS-R002).
"""

from __future__ import annotations

from datetime import datetime
from http import HTTPStatus
from typing import Annotated, cast

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from app.contexts.customers.application.customers import Customers
from app.contexts.customers.domain.customer import Customer, CustomerChanges
from app.platform.auth import current_principal, require_role
from app.platform.http import (
    API_PREFIX,
    ChangeRequest,
    CollectionResponse,
    RequestedPage,
    collection,
    fields_in_body,
)
from app.shared.principal import Principal, Role

_TAG = "clientes"

_Anyone = Annotated[Principal, Depends(current_principal)]
_Manager = Annotated[Principal, Depends(require_role(Role.OWNER, Role.ADMIN))]


class NewCustomerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    phone: str | None = None
    notes: str | None = None


class CustomerChangeRequest(ChangeRequest):
    # Se puede omitir, pero no enviar como null. Con `| None` se admitiria.
    name: str = None  # type: ignore[assignment]
    # Aqui null si vale: vacia el dato.
    phone: str | None = None
    notes: str | None = None


class CustomerSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str


class CustomerResponse(BaseModel):
    id: str
    name: str
    phone: str | None
    notes: str | None
    created_at: datetime


def _describe(customer: Customer) -> CustomerResponse:
    return CustomerResponse(
        id=customer.id,
        name=customer.name,
        phone=customer.phone,
        notes=customer.notes,
        created_at=customer.created_at,
    )


def create_customers_router(customers: Customers) -> APIRouter:
    router = APIRouter(prefix=f"{API_PREFIX}/customers", tags=[_TAG])

    @router.get("", summary="Clientes de tu taller")
    def list_customers(actor: _Anyone, page: RequestedPage) -> CollectionResponse[CustomerResponse]:
        return collection(customers.list_page(actor, page), page, _describe)

    @router.post("", status_code=HTTPStatus.CREATED, summary="Dar de alta un cliente")
    def create_customer(actor: _Anyone, body: NewCustomerRequest) -> CustomerResponse:
        with fields_in_body({}):
            return _describe(customers.create(actor, **body.model_dump()))

    @router.get("/{customer_id}", summary="Consultar un cliente")
    def get_customer(actor: _Anyone, customer_id: str) -> CustomerResponse:
        return _describe(customers.get(actor, customer_id))

    @router.patch("/{customer_id}", summary="Modificar un cliente")
    def change_customer(
        actor: _Anyone, customer_id: str, body: CustomerChangeRequest
    ) -> CustomerResponse:
        changes = cast(CustomerChanges, body.model_dump(exclude_unset=True))
        with fields_in_body({}):
            return _describe(customers.change(actor, customer_id, changes))

    @router.delete(
        "/{customer_id}",
        status_code=HTTPStatus.NO_CONTENT,
        summary="Borrar un cliente para siempre, dejando sus coches sin cliente",
    )
    def delete_customer(actor: _Manager, customer_id: str) -> None:
        customers.delete(actor, customer_id)

    return router


def create_customer_searches_router(customers: Customers) -> APIRouter:
    """Es POST porque un nombre en la direccion quedaria en el historial (SEA-R006)."""
    router = APIRouter(prefix=f"{API_PREFIX}/customer-searches", tags=[_TAG])

    @router.post("", summary="Buscar entre los clientes de tu taller")
    def search_customers(
        actor: _Anyone, body: CustomerSearchRequest, page: RequestedPage
    ) -> CollectionResponse[CustomerResponse]:
        with fields_in_body({}):
            return collection(customers.search(actor, body.text, page), page, _describe)

    return router
