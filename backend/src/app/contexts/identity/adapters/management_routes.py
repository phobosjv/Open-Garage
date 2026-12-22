"""Rutas para gestionar talleres y cuentas.

Cuelgan de `protected_router`, que exige la sesion. Aqui se exige el rol (SEC-R005).
"""

from __future__ import annotations

from datetime import datetime
from http import HTTPStatus
from typing import Annotated, Literal, Self

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.contexts.identity.application.management import Accounts, Workshops
from app.contexts.identity.domain.account import Account
from app.contexts.identity.domain.workshop import Workshop
from app.platform.auth import require_role
from app.platform.http import (
    API_PREFIX,
    CollectionResponse,
    RequestedPage,
    collection,
    fields_in_body,
)
from app.shared.principal import Principal, Role

_Manager = Annotated[Principal, Depends(require_role(Role.OWNER, Role.ADMIN))]
_Admin = Annotated[Principal, Depends(require_role(Role.ADMIN))]


class NewAccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str
    role: Literal[Role.USER, Role.OWNER] = Role.USER


class AccountChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool


class NewWorkshopRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    owner_username: str


class WorkshopChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Se pueden omitir, pero no enviar como null. Con `str | None` se admitiria.
    name: str = None  # type: ignore[assignment]
    is_active: bool = None  # type: ignore[assignment]

    @model_validator(mode="after")
    def _says_what_to_change(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("no se indica ningun cambio")
        return self


class AccountResponse(BaseModel):
    id: str
    username: str
    role: Role
    is_active: bool
    must_change_password: bool
    created_at: datetime


class WorkshopResponse(BaseModel):
    id: str
    name: str
    is_active: bool
    created_at: datetime


class TemporaryPasswordResponse(BaseModel):
    temporary_password: str = Field(repr=False)
    temporary_password_expires_at: datetime


class NewAccountResponse(TemporaryPasswordResponse):
    account: AccountResponse


class NewWorkshopResponse(TemporaryPasswordResponse):
    workshop: WorkshopResponse
    owner: AccountResponse


def _describe_account(account: Account) -> AccountResponse:
    return AccountResponse(
        id=account.id,
        username=account.username,
        role=account.role,
        is_active=account.is_active,
        must_change_password=account.must_change_password,
        created_at=account.created_at,
    )


def _describe_workshop(workshop: Workshop) -> WorkshopResponse:
    return WorkshopResponse(
        id=workshop.id,
        name=workshop.name,
        is_active=workshop.is_active,
        created_at=workshop.created_at,
    )


def create_accounts_router(accounts: Accounts) -> APIRouter:
    router = APIRouter(prefix=f"{API_PREFIX}/accounts", tags=["cuentas"])

    @router.get("", summary="Cuentas de mi taller")
    def list_accounts(actor: _Manager, page: RequestedPage) -> CollectionResponse[AccountResponse]:
        return collection(accounts.list_page(actor, page), page, _describe_account)

    @router.post("", status_code=HTTPStatus.CREATED, summary="Crear una cuenta en mi taller")
    def create_account(actor: _Manager, body: NewAccountRequest) -> NewAccountResponse:
        with fields_in_body({}):
            password = accounts.create(actor, body.username, body.role)
        return NewAccountResponse(
            account=_describe_account(password.account),
            temporary_password=password.text,
            temporary_password_expires_at=password.expires_at,
        )

    @router.patch("/{account_id}", summary="Desactivar o reactivar una cuenta")
    def change_account(
        actor: _Manager, account_id: str, body: AccountChangeRequest
    ) -> AccountResponse:
        return _describe_account(accounts.set_active(actor, account_id, body.is_active))

    @router.post(
        "/{account_id}/password-resets",
        status_code=HTTPStatus.CREATED,
        summary="Restablecer la contraseña de otra persona",
    )
    def reset_password(actor: _Manager, account_id: str) -> TemporaryPasswordResponse:
        password = accounts.reset_password(actor, account_id)
        return TemporaryPasswordResponse(
            temporary_password=password.text, temporary_password_expires_at=password.expires_at
        )

    return router


def create_workshops_router(workshops: Workshops) -> APIRouter:
    router = APIRouter(prefix=f"{API_PREFIX}/workshops", tags=["talleres"])

    @router.get("", summary="Talleres")
    def list_workshops(actor: _Admin, page: RequestedPage) -> CollectionResponse[WorkshopResponse]:
        return collection(workshops.list_page(actor, page), page, _describe_workshop)

    @router.post(
        "", status_code=HTTPStatus.CREATED, summary="Crear un taller con su primer responsable"
    )
    def create_workshop(actor: _Admin, body: NewWorkshopRequest) -> NewWorkshopResponse:
        with fields_in_body({"username": "owner_username"}):
            workshop, password = workshops.create(actor, body.name, body.owner_username)
        return NewWorkshopResponse(
            workshop=_describe_workshop(workshop),
            owner=_describe_account(password.account),
            temporary_password=password.text,
            temporary_password_expires_at=password.expires_at,
        )

    @router.patch("/{workshop_id}", summary="Renombrar, desactivar o reactivar un taller")
    def change_workshop(
        actor: _Admin, workshop_id: str, body: WorkshopChangeRequest
    ) -> WorkshopResponse:
        with fields_in_body({}):
            workshop = workshops.change(actor, workshop_id, body.name, body.is_active)
        return _describe_workshop(workshop)

    @router.get("/{workshop_id}/owners", summary="Responsables de un taller")
    def list_owners(
        actor: _Admin, workshop_id: str, page: RequestedPage
    ) -> CollectionResponse[AccountResponse]:
        return collection(workshops.list_owners(actor, workshop_id, page), page, _describe_account)

    return router
