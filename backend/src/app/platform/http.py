"""Borde HTTP comun: formato de error, cabeceras y registro de peticiones.

FND-R004: todo error sale con el formato de API-R003 y sin detalles internos.
FND-R005: del registro quedan fuera la direccion real, sus parametros, el cuerpo y
las cabeceras. Se anota la plantilla de la ruta: una busqueda puede contener una
matricula o un nombre.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from http import HTTPStatus
from typing import Annotated, Any, Self

import structlog
from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, model_validator
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.platform.auth import delete_session_cookie
from app.platform.logging import get_logger
from app.shared.errors import (
    ConflictError,
    DomainError,
    FileTooLargeError,
    InvalidCredentialsError,
    NotFoundError,
    PasswordChangeRequiredError,
    PermissionDeniedError,
    ServiceUnavailableError,
    StorageFullError,
    TooManyAttemptsError,
    UnauthenticatedError,
    ValidationError,
)
from app.shared.ids import new_id
from app.shared.pagination import DEFAULT_LIMIT, MAX_LIMIT, MAX_OFFSET, Page, PagedResult

# Va en el router de cada modulo. Si se anadiera al incluirlo, el registro lo perderia.
API_PREFIX = "/api/v1"
REQUEST_ID_HEADER = "X-Request-ID"
RESTORING_MESSAGE = "Se está restaurando una copia. Vuelve a intentarlo en unos minutos"

_DOMAIN_STATUS: tuple[tuple[type[DomainError], HTTPStatus], ...] = (
    (UnauthenticatedError, HTTPStatus.UNAUTHORIZED),
    (InvalidCredentialsError, HTTPStatus.UNAUTHORIZED),
    (PasswordChangeRequiredError, HTTPStatus.FORBIDDEN),
    (TooManyAttemptsError, HTTPStatus.TOO_MANY_REQUESTS),
    (ValidationError, HTTPStatus.UNPROCESSABLE_ENTITY),
    (PermissionDeniedError, HTTPStatus.FORBIDDEN),
    (NotFoundError, HTTPStatus.NOT_FOUND),
    (ConflictError, HTTPStatus.CONFLICT),
    (FileTooLargeError, HTTPStatus.REQUEST_ENTITY_TOO_LARGE),
    (StorageFullError, HTTPStatus.INSUFFICIENT_STORAGE),
    (ServiceUnavailableError, HTTPStatus.SERVICE_UNAVAILABLE),
)

_FRAMEWORK_ERRORS: dict[int, tuple[str, str]] = {
    HTTPStatus.FORBIDDEN: ("permission_denied", "No tienes permiso para esta operación"),
    HTTPStatus.NOT_FOUND: ("not_found", "No se encontró lo que buscas"),
    HTTPStatus.METHOD_NOT_ALLOWED: ("method_not_allowed", "Operación no admitida"),
}


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict[str, object]


class ErrorResponse(BaseModel):
    error: ErrorBody


# Para el esquema OpenAPI de cada router: si no, anunciaria el formato de FastAPI.
ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    "default": {"model": ErrorResponse, "description": "Error"}
}


class ChangeRequest(BaseModel):
    """Lo que no se envia no cambia, pero hay que enviar algo."""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def _says_what_to_change(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("no se indica ningun cambio")
        return self


def _requested_page(
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    offset: Annotated[int, Query(ge=0, le=MAX_OFFSET)] = 0,
) -> Page:
    return Page(limit, offset)


RequestedPage = Annotated[Page, Depends(_requested_page)]


class CollectionResponse[Item](BaseModel):
    items: list[Item]
    total: int
    limit: int
    offset: int


def collection[Entity, Item](
    result: PagedResult[Entity], page: Page, to_item: Callable[[Entity], Item]
) -> CollectionResponse[Item]:
    """Todas las colecciones responden igual (API-R004)."""
    items = [to_item(entity) for entity in result.items]
    return CollectionResponse(items=items, total=result.total, limit=page.limit, offset=page.offset)


def _error(
    status: int, code: str, message: str, details: dict[str, object] | None = None
) -> JSONResponse:
    error = ErrorBody(code=code, message=message, details=details or {})
    return JSONResponse(ErrorResponse(error=error).model_dump(), status_code=status)


@contextmanager
def fields_in_body(names: Mapping[str, str]) -> Iterator[None]:
    """El dominio no sabe como se llaman sus campos en el cuerpo de la peticion.

    `names` solo lleva los que alli se llaman de otra forma.
    """
    with _fields_in("body", names):
        yield


@contextmanager
def fields_in_query() -> Iterator[None]:
    """Lo mismo, cuando el dato va en la direccion."""
    with _fields_in("query", {}):
        yield


@contextmanager
def fields_in_path() -> Iterator[None]:
    """Lo mismo, cuando el dato es parte de la ruta."""
    with _fields_in("path", {}):
        yield


@contextmanager
def _fields_in(place: str, names: Mapping[str, str]) -> Iterator[None]:
    try:
        yield
    except DomainError as error:
        fields = error.details.get("fields")
        if isinstance(fields, list):
            error.details["fields"] = [f"{place}.{names.get(field, field)}" for field in fields]
        raise


def _handle_domain_error(request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, DomainError)
    status = next(
        (status for kind, status in _DOMAIN_STATUS if isinstance(error, kind)),
        HTTPStatus.BAD_REQUEST,
    )
    response = _error(status, error.code, error.message, error.details)
    if isinstance(error, UnauthenticatedError):
        delete_session_cookie(request)
    if isinstance(error, TooManyAttemptsError):
        response.headers["Retry-After"] = str(error.details["retry_after_seconds"])
    return response


def _handle_invalid_request(_request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, RequestValidationError)
    fields = [".".join(str(part) for part in item["loc"]) for item in error.errors()]
    return _error(
        HTTPStatus.UNPROCESSABLE_ENTITY,
        "validation_error",
        "Hay datos que no son válidos",
        {"fields": fields},
    )


def _handle_framework_error(_request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, HTTPException)
    code, message = _FRAMEWORK_ERRORS.get(
        error.status_code, ("validation_error", "La petición no es válida")
    )
    return _error(error.status_code, code, message)


class RequestContextMiddleware:
    """Da un identificador a cada peticion, la registra y recoge lo inesperado."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app
        self._log = get_logger("http")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        request_id = new_id()
        status: int = HTTPStatus.INTERNAL_SERVER_ERROR
        response_started = False

        async def send_with_headers(message: Message) -> None:
            nonlocal status, response_started
            if message["type"] == "http.response.start":
                status, response_started = message["status"], True
                headers = MutableHeaders(scope=message)
                headers[REQUEST_ID_HEADER] = request_id
                # Casi todo lo que responde la API es privado. Una ruta puede decir otra cosa.
                headers.setdefault("Cache-Control", "no-store")
            await send(message)

        started_at = time.perf_counter()
        with structlog.contextvars.bound_contextvars(request_id=request_id):
            try:
                await self._app(scope, receive, send_with_headers)
            except Exception:
                self._log.exception("unexpected_error")
                if response_started:
                    raise
                response = _error(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    "internal_error",
                    "Ha ocurrido un error inesperado",
                    {"request_id": request_id},
                )
                await response(scope, receive, send_with_headers)
            finally:
                self._log.info("http_request", **_summary(scope, status, started_at))


class MaintenanceMiddleware:
    """Mientras se restaura una copia, la API responde 503 a todo (OPS-R009).

    La salud no esta bajo /api/: sigue respondiendo, y Docker no da la API por averiada.
    """

    def __init__(self, app: ASGIApp, is_on: Callable[[], bool]) -> None:
        self._app = app
        self._is_on = is_on

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"].startswith("/api/") and self._is_on():
            response = _error(
                HTTPStatus.SERVICE_UNAVAILABLE,
                ServiceUnavailableError.code,
                RESTORING_MESSAGE,
                {"reason": "restoring"},
            )
            await response(scope, receive, send)
            return
        await self._app(scope, receive, send)


def _summary(scope: Scope, status: int, started_at: float) -> dict[str, Any]:
    route = scope.get("route")
    return {
        "method": scope["method"],
        "route": getattr(route, "path", "sin_ruta"),
        "status": int(status),
        "duration_ms": round((time.perf_counter() - started_at) * 1000),
    }


def install_http_conventions(
    app: FastAPI, in_maintenance: Callable[[], bool] | None = None
) -> None:
    """`in_maintenance`: si se esta restaurando una copia. Sin el, nunca."""
    if in_maintenance is not None:
        # Antes que el registro, para quedar dentro: el 503 lleva su identificador y se anota.
        app.add_middleware(MaintenanceMiddleware, is_on=in_maintenance)
    app.add_middleware(RequestContextMiddleware)
    app.add_exception_handler(DomainError, _handle_domain_error)
    app.add_exception_handler(RequestValidationError, _handle_invalid_request)
    app.add_exception_handler(HTTPException, _handle_framework_error)
