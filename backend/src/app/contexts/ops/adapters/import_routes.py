"""Importar una copia exportada: `POST /backup-imports`, solo el `admin` (ops_contracts.md).

El fichero, de hasta 64 GB, se escribe en `entrada/` segun llega. `request.form()` lo guardaria
antes entero en el disco del contenedor, sin saber si cabe ni si es una exportacion (API-R005).
"""

from __future__ import annotations

from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from python_multipart.exceptions import FormParserError
from python_multipart.multipart import MultipartParser, parse_options_header
from starlette.requests import ClientDisconnect

from app.contexts.ops.adapters.routes import RequestResponse, describe_request, usable_target
from app.contexts.ops.application.importing import ImportBackup, ReceivingImport
from app.platform.auth import require_role
from app.platform.http import API_PREFIX, fields_in_body
from app.shared.principal import Principal, Role

_Admin = Annotated[Principal, Depends(require_role(Role.ADMIN))]

_FIELD = b"file"
# Lo que llega se pasa al lector en trozos de este tamano: menos saltos entre hilos.
_BATCH_BYTES = 1024 * 1024
# Como la ruta lee el formulario ella misma, FastAPI no sabe que lo espera.
_FORM = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "properties": {"file": {"type": "string", "format": "binary"}},
                    "required": ["file"],
                }
            }
        },
    }
}


def _malformed(*where: str) -> RequestValidationError:
    return RequestValidationError([{"loc": ("body", *where)}])


class _FormReader:
    """Un formulario con un solo campo, `file`, que se pasa a la importacion segun llega."""

    def __init__(self, boundary: bytes, receiving: ReceivingImport) -> None:
        self._receiving = receiving
        self._header = (bytearray(), bytearray())
        self._disposition = b""
        self._parts = 0
        self._ended = False
        callbacks = {
            "on_part_begin": self._part_begin,
            "on_header_field": lambda data, start, end: self._header[0].extend(data[start:end]),
            "on_header_value": lambda data, start, end: self._header[1].extend(data[start:end]),
            "on_header_end": self._header_end,
            "on_headers_finished": self._headers_finished,
            "on_part_data": lambda data, start, end: self._receiving.write(data[start:end]),
            "on_end": self._end,
        }
        self._parser = MultipartParser(boundary, callbacks)  # type: ignore[arg-type]

    def write(self, data: bytes) -> None:
        self._parser.write(data)

    def finish(self) -> None:
        self._parser.finalize()
        if not self._ended:
            raise _malformed()
        if self._parts == 0:
            raise _malformed("file")

    def _part_begin(self) -> None:
        self._parts += 1
        self._disposition = b""
        if self._parts > 1:
            raise _malformed()

    def _header_end(self) -> None:
        field, value = self._header
        if bytes(field).lower() == b"content-disposition":
            self._disposition = bytes(value)
        field.clear()
        value.clear()

    def _headers_finished(self) -> None:
        kind, options = parse_options_header(self._disposition)
        if kind != b"form-data" or options.get(b"name") != _FIELD:
            raise _malformed()

    def _end(self) -> None:
        self._ended = True


def _announced(request: Request) -> int:
    announced = request.headers.get("Content-Length", "")
    if not announced.isdecimal():
        raise HTTPException(HTTPStatus.LENGTH_REQUIRED)
    return int(announced)


def _boundary(request: Request) -> bytes:
    kind, options = parse_options_header(request.headers.get("Content-Type", ""))
    boundary = options.get(b"boundary")
    if kind != b"multipart/form-data" or not boundary:
        raise _malformed()
    return boundary


async def _receive(request: Request, reader: _FormReader) -> None:
    batch = bytearray()
    try:
        async for chunk in request.stream():
            batch += chunk
            if len(batch) >= _BATCH_BYTES:
                await run_in_threadpool(reader.write, bytes(batch))
                batch.clear()
        await run_in_threadpool(reader.write, bytes(batch))
        await run_in_threadpool(reader.finish)
    except (FormParserError, ClientDisconnect):
        # Mal formado, o cancelado a medias.
        raise _malformed() from None


def create_imports_router(imports: ImportBackup) -> APIRouter:
    router = APIRouter(prefix=API_PREFIX, tags=["copias"])

    @router.post(
        "/backup-imports",
        status_code=HTTPStatus.ACCEPTED,
        summary="Importar una copia exportada",
        openapi_extra=_FORM,
    )
    async def import_backup(actor: _Admin, request: Request) -> RequestResponse:
        announced = _announced(request)
        boundary = _boundary(request)
        with usable_target():
            receiving = await run_in_threadpool(imports.receive, actor, announced)
        try:
            with usable_target(), fields_in_body({}):
                await _receive(request, _FormReader(boundary, receiving))
                created = await run_in_threadpool(receiving.finish)
        except BaseException:
            # Sin esperar a otro hilo: si se ha cancelado, no habria otra ocasion.
            receiving.discard()
            raise
        return describe_request(created)

    return router
