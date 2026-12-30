"""Subir un documento, y el tamano maximo.

FastAPI leeria el fichero entero antes de comprobar la sesion. Por eso esta ruta lee ella misma
el formulario, cuando ya se sabe que se va a admitir.
"""

from __future__ import annotations

from collections.abc import Callable
from http import HTTPStatus
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, ValidationError
from starlette.datastructures import FormData
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import ClientDisconnect

from app.contexts.documents.adapters.document_routes import (
    DOCUMENTS_PATH,
    TAG,
    Day,
    DocumentResponse,
    describe_document,
)
from app.contexts.documents.application.preparations import Preparations
from app.contexts.documents.application.uploads import Uploads
from app.contexts.documents.domain.document import Document, DocumentKind
from app.contexts.documents.domain.settings import DocumentSettings
from app.platform.auth import current_principal, require_role
from app.platform.http import API_PREFIX, ChangeRequest, fields_in_body
from app.shared.principal import Principal, Role

_Anyone = Annotated[Principal, Depends(current_principal)]
_Admin = Annotated[Principal, Depends(require_role(Role.ADMIN))]

_LISTS = {"brands", "model_ids", "vehicle_ids"}
# Los campos van en memoria. Caben de sobra los validos, y alguno mas para poder decir cual sobra.
_MAX_FIELDS = 200
_MAX_FIELD_BYTES = 64 * 1024


class NewDocumentForm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: UploadFile
    title: str
    kind: DocumentKind
    category_id: str
    description: str | None = None
    issued_on: Day | None = None
    expires_on: Day | None = None
    is_general: bool = False
    brands: list[str] = []
    model_ids: list[str] = []
    vehicle_ids: list[str] = []


class SettingsChangeRequest(ChangeRequest):
    # Se puede omitir, pero no enviar como null. Con `| None` se admitiria.
    max_upload_mb: int = None  # type: ignore[assignment]


class SettingsResponse(BaseModel):
    max_upload_mb: int


def _describe_form() -> dict[str, Any]:
    """Como la ruta lee el formulario ella misma, FastAPI no sabe que lo espera."""
    schema = NewDocumentForm.model_json_schema(ref_template="#/components/schemas/{model}")
    del schema["$defs"]
    content = {"multipart/form-data": {"schema": schema}}
    return {"requestBody": {"required": True, "content": content}}


def _require_fitting_size(uploads: Uploads) -> Callable[[Request], None]:
    def guard(request: Request) -> None:
        announced = request.headers.get("Content-Length", "")
        if not announced.isdecimal():
            raise HTTPException(HTTPStatus.LENGTH_REQUIRED)
        uploads.ensure_fits(int(announced))

    return guard


async def _receive_form(request: Request) -> FormData:
    try:
        return await request.form(
            max_files=1, max_fields=_MAX_FIELDS, max_part_size=_MAX_FIELD_BYTES
        )
    except (StarletteHTTPException, ClientDisconnect):
        # Mal formado, con dos ficheros o cancelado a medias. Lo recibido ya se ha borrado.
        raise RequestValidationError([{"loc": ("body",)}]) from None


def _validated(form: FormData) -> NewDocumentForm:
    values = {name: form.getlist(name) for name in form}
    # Un dato repetido se queda como lista, y asi se rechaza.
    data = {
        name: items if name in _LISTS or len(items) > 1 else items[0]
        for name, items in values.items()
    }
    try:
        return NewDocumentForm.model_validate(data)
    except ValidationError as error:
        problems = [{"loc": ("body", *item["loc"])} for item in error.errors()]
        raise RequestValidationError(problems) from None


def _upload(uploads: Uploads, actor: Principal, new: NewDocumentForm) -> Document:
    with fields_in_body({}):
        return uploads.upload(
            actor,
            new.file.file,
            title=new.title,
            kind=new.kind,
            category_id=new.category_id,
            description=new.description,
            issued_on=new.issued_on,
            expires_on=new.expires_on,
            is_general=new.is_general,
            brand_names=new.brands,
            model_ids=new.model_ids,
            vehicle_ids=new.vehicle_ids,
            original_name=new.file.filename or "",
        )


def create_uploads_router(uploads: Uploads, preparations: Preparations) -> APIRouter:
    router = APIRouter(prefix=DOCUMENTS_PATH, tags=[TAG])

    @router.post(
        "",
        status_code=HTTPStatus.CREATED,
        summary="Subir un documento",
        dependencies=[Depends(_require_fitting_size(uploads))],
        openapi_extra=_describe_form(),
    )
    async def upload_document(actor: _Anyone, request: Request) -> DocumentResponse:
        form = await _receive_form(request)
        try:
            document = await run_in_threadpool(_upload, uploads, actor, _validated(form))
        finally:
            await form.close()
        return await run_in_threadpool(describe_document, document, actor, preparations)

    return router


def create_document_settings_router(uploads: Uploads) -> APIRouter:
    router = APIRouter(prefix=f"{API_PREFIX}/document-settings", tags=[TAG])

    @router.get("", summary="Tamaño máximo de un documento")
    def get_settings() -> SettingsResponse:
        return SettingsResponse(max_upload_mb=uploads.settings().max_upload_mb)

    @router.patch("", summary="Cambiar el tamaño máximo para todos los talleres")
    def change_settings(actor: _Admin, body: SettingsChangeRequest) -> SettingsResponse:
        with fields_in_body({}):
            settings = uploads.change_settings(actor, DocumentSettings(body.max_upload_mb))
        return SettingsResponse(max_upload_mb=settings.max_upload_mb)

    return router
