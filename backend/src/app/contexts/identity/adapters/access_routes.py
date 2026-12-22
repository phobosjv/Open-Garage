"""Rutas para entrar, salir y cambiar la contrasena, y proteccion de todas las demas."""

from __future__ import annotations

from collections.abc import Callable
from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Security
from fastapi.security import APIKeyCookie
from pydantic import BaseModel, ConfigDict, Field

from app.contexts.identity.application.access import Access
from app.contexts.identity.ports.repositories import ActiveSession
from app.platform.auth import SESSION_COOKIE, delete_session_cookie, send_session_cookie
from app.platform.http import API_PREFIX, ERROR_RESPONSES, fields_in_body
from app.shared.errors import PasswordChangeRequiredError, UnauthenticatedError
from app.shared.principal import Role

# Una contrasena de 128 caracteres puede llegar con hasta 512, segun como codifique las
# tildes el teclado. Sin limite, un texto enorme tendria ocupado el servidor.
_MAX_LENGTH = 512

# repr=False: si algun dia se registra la peticion, la contrasena no va en ella (SEC-R001).
# No es SecretStr porque admite texto Unicode incorrecto, con el que Argon2id falla.
_Password = Annotated[str, Field(max_length=_MAX_LENGTH, repr=False)]

_cookie = APIKeyCookie(name=SESSION_COOKIE, scheme_name="session", auto_error=False)
_SessionToken = Annotated[str | None, Security(_cookie)]


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(max_length=_MAX_LENGTH)
    password: _Password


class PasswordChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: _Password
    new_password: _Password


class SessionAccount(BaseModel):
    id: str
    username: str
    role: Role


class SessionWorkshop(BaseModel):
    id: str
    name: str


class SessionResponse(BaseModel):
    account: SessionAccount
    workshop: SessionWorkshop
    must_change_password: bool


def _describe(active: ActiveSession) -> SessionResponse:
    account, workshop = active.account, active.workshop
    return SessionResponse(
        account=SessionAccount(id=account.id, username=account.username, role=account.role),
        workshop=SessionWorkshop(id=workshop.id, name=workshop.name),
        must_change_password=account.must_change_password,
    )


def _active_session(request: Request) -> ActiveSession:
    active: ActiveSession = request.state.active_session
    return active


_Active = Annotated[ActiveSession, Depends(_active_session)]


def _require_session(access: Access) -> Callable[..., None]:
    def guard(request: Request, token: _SessionToken) -> None:
        if token is None:
            raise UnauthenticatedError
        current = access.identify(token)
        request.state.active_session = current.active
        request.state.principal = current.active.principal
        if current.was_extended:
            send_session_cookie(request, token)

    return guard


def _require_own_password(active: _Active) -> None:
    """La temporal la conoce tambien quien la creo: solo sirve para cambiarla (IDN-R005)."""
    if active.account.must_change_password:
        raise PasswordChangeRequiredError


def protected_router(access: Access) -> APIRouter:
    """De aqui cuelgan las rutas de todos los modulos: nacen protegidas (IDN-R012)."""
    return APIRouter(
        dependencies=[Depends(_require_session(access)), Depends(_require_own_password)],
        responses=ERROR_RESPONSES,
    )


def create_access_router(access: Access) -> APIRouter:
    router = APIRouter(tags=["acceso"], responses=ERROR_RESPONSES)
    router.include_router(_login_router(access))
    router.include_router(_own_session_router(access))
    return router


def _login_router(access: Access) -> APIRouter:
    """La unica ruta de la API que no exige sesion."""
    router = APIRouter(prefix=API_PREFIX)

    @router.post("/sessions", status_code=HTTPStatus.CREATED, summary="Entrar")
    def log_in(request: Request, body: LoginRequest) -> SessionResponse:
        previous_token = request.cookies.get(SESSION_COOKIE)
        opened = access.log_in(body.username, body.password, previous_token)
        send_session_cookie(request, opened.token)
        return _describe(opened.active)

    return router


def _own_session_router(access: Access) -> APIRouter:
    """Lo unico que se puede hacer sin cambiar antes la contrasena temporal."""
    router = APIRouter(prefix=API_PREFIX, dependencies=[Depends(_require_session(access))])

    @router.get("/sessions/current", summary="Quién soy")
    def current_session(active: _Active) -> SessionResponse:
        return _describe(active)

    @router.delete("/sessions/current", status_code=HTTPStatus.NO_CONTENT, summary="Salir")
    def log_out(request: Request) -> None:
        access.log_out(request.cookies[SESSION_COOKIE])
        delete_session_cookie(request)

    @router.put(
        "/accounts/me/password",
        status_code=HTTPStatus.NO_CONTENT,
        summary="Cambiar mi contraseña",
    )
    def change_password(request: Request, body: PasswordChangeRequest, active: _Active) -> None:
        with fields_in_body({"password": "new_password"}):
            opened = access.change_password(active, body.current_password, body.new_password)
        send_session_cookie(request, opened.token)

    return router
