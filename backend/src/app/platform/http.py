"""Borde HTTP comun: formato de error y registro de peticiones.

FND-R004: todo error sale con el formato de API-R003 y sin detalles internos.
FND-R005: del registro quedan fuera la direccion real, sus parametros, el cuerpo y
las cabeceras. Se anota la plantilla de la ruta: una busqueda puede contener una
matricula o un nombre.
"""

from __future__ import annotations

import time
from http import HTTPStatus
from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.platform.logging import get_logger
from app.shared.errors import (
    ConflictError,
    DomainError,
    NotFoundError,
    PermissionDeniedError,
    ServiceUnavailableError,
    ValidationError,
)
from app.shared.ids import new_id

REQUEST_ID_HEADER = "X-Request-ID"

_DOMAIN_STATUS: tuple[tuple[type[DomainError], HTTPStatus], ...] = (
    (ValidationError, HTTPStatus.UNPROCESSABLE_ENTITY),
    (PermissionDeniedError, HTTPStatus.FORBIDDEN),
    (NotFoundError, HTTPStatus.NOT_FOUND),
    (ConflictError, HTTPStatus.CONFLICT),
    (ServiceUnavailableError, HTTPStatus.SERVICE_UNAVAILABLE),
)

_FRAMEWORK_ERRORS: dict[int, tuple[str, str]] = {
    HTTPStatus.FORBIDDEN: ("permission_denied", "No tienes permiso para esta operación"),
    HTTPStatus.NOT_FOUND: ("not_found", "No se encontró lo que buscas"),
    HTTPStatus.METHOD_NOT_ALLOWED: ("method_not_allowed", "Operación no admitida"),
}


def _error(
    status: int, code: str, message: str, details: dict[str, object] | None = None
) -> JSONResponse:
    body = {"error": {"code": code, "message": message, "details": details or {}}}
    return JSONResponse(body, status_code=status)


def _handle_domain_error(_request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, DomainError)
    status = next(
        (status for kind, status in _DOMAIN_STATUS if isinstance(error, kind)),
        HTTPStatus.BAD_REQUEST,
    )
    return _error(status, error.code, error.message, error.details)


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

        async def send_with_id(message: Message) -> None:
            nonlocal status, response_started
            if message["type"] == "http.response.start":
                status, response_started = message["status"], True
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        started_at = time.perf_counter()
        with structlog.contextvars.bound_contextvars(request_id=request_id):
            try:
                await self._app(scope, receive, send_with_id)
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
                await response(scope, receive, send_with_id)
            finally:
                self._log.info("http_request", **_summary(scope, status, started_at))


def _summary(scope: Scope, status: int, started_at: float) -> dict[str, Any]:
    route = scope.get("route")
    return {
        "method": scope["method"],
        "route": getattr(route, "path", "sin_ruta"),
        "status": int(status),
        "duration_ms": round((time.perf_counter() - started_at) * 1000),
    }


def install_http_conventions(app: FastAPI) -> None:
    app.add_middleware(RequestContextMiddleware)
    app.add_exception_handler(DomainError, _handle_domain_error)
    app.add_exception_handler(RequestValidationError, _handle_invalid_request)
    app.add_exception_handler(HTTPException, _handle_framework_error)
