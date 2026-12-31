"""Rutas del nombre y el logo de la aplicacion (ADR-0026).

Las de leerlos no exigen sesion (IDN-R018): no cuelgan de `protected_router`. Las de cambiarlos si,
y exigen el rol `admin` (SEC-R005).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from http import HTTPStatus
from pathlib import PurePosixPath
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict
from starlette.requests import ClientDisconnect
from starlette.responses import FileResponse

from app.contexts.identity.application.installation import Branding
from app.contexts.identity.domain.installation import (
    MAX_LOGO_BYTES,
    Installation,
    InvalidLogoError,
    LogoTooHeavyError,
)
from app.platform.auth import require_role
from app.platform.http import API_PREFIX, ERROR_RESPONSES, fields_in_body
from app.shared.principal import Principal, Role

INSTALLATION_PATH = f"{API_PREFIX}/installation"
_TAG = "instalación"
_VERSION_LENGTH = 8

_PNG = "image/png"
_CONTENT = {_PNG: {"schema": {"type": "string", "format": "binary"}}}
_IMAGE_RESPONSES: dict[int | str, dict[str, Any]] = {
    200: {"description": "La imagen", "content": _CONTENT}
}
# La ruta lee el cuerpo ella misma, y FastAPI no sabe que lo espera.
_LOGO_BODY = {"requestBody": {"required": True, "content": _CONTENT}}
_HEADERS = {
    "Content-Disposition": "inline",
    # Nada de lo subido se ejecuta, ni aunque el navegador se empene (SEC-R010).
    "Content-Security-Policy": "default-src 'none'",
    "X-Content-Type-Options": "nosniff",
    # Es igual para todos, y un logo nuevo tiene otra direccion: esta no cambia nunca.
    "Cache-Control": "public, max-age=31536000, immutable",
}


class InstallationChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str


class InstallationResponse(BaseModel):
    name: str
    logo_url: str | None
    icon_url: str | None


def _describe(installation: Installation) -> InstallationResponse:
    """Las direcciones cambian con cada logo: el navegador nunca muestra el anterior."""
    if installation.logo_path is None:
        return InstallationResponse(name=installation.name, logo_url=None, icon_url=None)
    version = PurePosixPath(installation.logo_path).stem[:_VERSION_LENGTH]
    return InstallationResponse(
        name=installation.name,
        logo_url=f"{INSTALLATION_PATH}/logo?v={version}",
        icon_url=f"{INSTALLATION_PATH}/icon?v={version}",
    )


async def receive_logo(request: Request) -> bytes:
    """Deja de leer en cuanto se pasa: no se fia del tamano que anuncia la peticion."""
    received = bytearray()
    try:
        async for chunk in request.stream():
            received += chunk
            if len(received) > MAX_LOGO_BYTES:
                raise LogoTooHeavyError
    except ClientDisconnect:
        # Envio cancelado a medias. No es un fallo de la aplicacion.
        raise RequestValidationError([{"loc": ("body",)}]) from None
    return bytes(received)


# Va antes que el logo en cada ruta: el rol se comprueba sin haber leido la imagen.
_Admin = Annotated[Principal, Depends(require_role(Role.ADMIN))]
_Logo = Annotated[bytes, Depends(receive_logo)]


@contextmanager
def _logo_is_the_body() -> Iterator[None]:
    """El logo es el cuerpo entero, no un campo suyo."""
    try:
        yield
    except InvalidLogoError as error:
        error.details["fields"] = ["body"]
        raise


def create_installation_router(branding: Branding) -> APIRouter:
    """Sin sesion: la web los pide al abrirse, antes de entrar (IDN-R018)."""
    router = APIRouter(prefix=INSTALLATION_PATH, tags=[_TAG], responses=ERROR_RESPONSES)

    @router.get("", summary="Nombre y logo de la aplicación")
    def get_installation() -> InstallationResponse:
        return _describe(branding.current())

    @router.get(
        "/logo",
        summary="Logo de la aplicación",
        response_class=FileResponse,
        responses=_IMAGE_RESPONSES,
    )
    def get_logo() -> FileResponse:
        return FileResponse(branding.locate_logo(), headers=_HEADERS, media_type=_PNG)

    @router.get(
        "/icon",
        summary="Icono de la aplicación",
        response_class=FileResponse,
        responses=_IMAGE_RESPONSES,
    )
    def get_icon() -> FileResponse:
        return FileResponse(branding.locate_icon(), headers=_HEADERS, media_type=_PNG)

    return router


def create_installation_admin_router(branding: Branding) -> APIRouter:
    """Cuelga de `protected_router`, que exige la sesion."""
    router = APIRouter(prefix=INSTALLATION_PATH, tags=[_TAG])

    @router.patch("", summary="Cambiar el nombre de la aplicación")
    def rename(actor: _Admin, body: InstallationChangeRequest) -> InstallationResponse:
        with fields_in_body({}):
            return _describe(branding.rename(actor, body.name))

    @router.put("/logo", summary="Poner o cambiar el logo", openapi_extra=_LOGO_BODY)
    def put_logo(actor: _Admin, logo: _Logo) -> InstallationResponse:
        with _logo_is_the_body():
            return _describe(branding.put_logo(actor, logo))

    @router.delete("/logo", status_code=HTTPStatus.NO_CONTENT, summary="Quitar el logo")
    def delete_logo(actor: _Admin) -> None:
        branding.remove_logo(actor)

    return router
