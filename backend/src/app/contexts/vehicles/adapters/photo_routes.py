"""Rutas de la foto de portada de los coches del taller."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from http import HTTPStatus
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.exceptions import RequestValidationError
from starlette.requests import ClientDisconnect
from starlette.responses import FileResponse

from app.contexts.vehicles.adapters.unit_routes import (
    TAG,
    VEHICLES_PATH,
    VehicleResponse,
    describe_vehicle,
)
from app.contexts.vehicles.application.photos import Photos
from app.contexts.vehicles.domain.photo import (
    MAX_PHOTO_BYTES,
    InvalidPhotoError,
    PhotoTooHeavyError,
)
from app.platform.auth import current_principal
from app.shared.principal import Principal

_JPEG = "image/jpeg"
_CONTENT = {_JPEG: {"schema": {"type": "string", "format": "binary"}}}
_PHOTO_RESPONSES: dict[int | str, dict[str, Any]] = {
    200: {"description": "La foto", "content": _CONTENT}
}
# La ruta lee el cuerpo ella misma, y FastAPI no sabe que lo espera.
_PHOTO_BODY = {"requestBody": {"required": True, "content": _CONTENT}}
_HEADERS = {
    "Content-Disposition": "inline",
    # Nada de lo subido se ejecuta, ni aunque el navegador se empene (SEC-R010).
    "Content-Security-Policy": "default-src 'none'",
    "X-Content-Type-Options": "nosniff",
    # Una foto nueva tiene otra direccion: esta no cambia nunca.
    "Cache-Control": "private, max-age=31536000, immutable",
}


async def receive_photo(request: Request) -> bytes:
    """Deja de leer en cuanto se pasa: no se fia del tamano que anuncia la peticion."""
    received = bytearray()
    try:
        async for chunk in request.stream():
            received += chunk
            if len(received) > MAX_PHOTO_BYTES:
                raise PhotoTooHeavyError
    except ClientDisconnect:
        # Envio cancelado a medias. No es un fallo de la aplicacion.
        raise RequestValidationError([{"loc": ("body",)}]) from None
    return bytes(received)


_Anyone = Annotated[Principal, Depends(current_principal)]
_Photo = Annotated[bytes, Depends(receive_photo)]


@contextmanager
def _photo_is_the_body() -> Iterator[None]:
    """La foto es el cuerpo entero, no un campo suyo."""
    try:
        yield
    except InvalidPhotoError as error:
        error.details["fields"] = ["body"]
        raise


def create_photos_router(photos: Photos) -> APIRouter:
    router = APIRouter(prefix=f"{VEHICLES_PATH}/{{vehicle_id}}/photo", tags=[TAG])

    @router.get(
        "",
        summary="Foto de portada de un coche",
        response_class=FileResponse,
        responses=_PHOTO_RESPONSES,
    )
    def get_photo(actor: _Anyone, vehicle_id: str) -> FileResponse:
        return FileResponse(photos.locate(actor, vehicle_id), headers=_HEADERS, media_type=_JPEG)

    @router.put("", summary="Poner o cambiar la foto de portada", openapi_extra=_PHOTO_BODY)
    def put_photo(actor: _Anyone, vehicle_id: str, photo: _Photo) -> VehicleResponse:
        with _photo_is_the_body():
            return describe_vehicle(photos.put(actor, vehicle_id, photo))

    @router.delete("", status_code=HTTPStatus.NO_CONTENT, summary="Quitar la foto de portada")
    def delete_photo(actor: _Anyone, vehicle_id: str) -> None:
        photos.remove(actor, vehicle_id)

    return router
