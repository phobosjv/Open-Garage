"""Rutas de los documentos que ve un taller.

Cuelgan de `protected_router`, que exige la sesion. De ella sale el taller (WKS-R002).
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping
from dataclasses import asdict, dataclass
from datetime import date, datetime
from http import HTTPStatus
from pathlib import Path
from typing import Annotated, Any, cast
from urllib.parse import quote

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, BeforeValidator

from app.contexts.documents.application.documents import CategoryCount, Documents
from app.contexts.documents.application.preparations import Preparations
from app.contexts.documents.domain.document import (
    Document,
    DocumentChanges,
    DocumentKind,
    FileFormat,
)
from app.contexts.documents.domain.preparation import Preparation, PreparationState
from app.contexts.documents.ports.search import DocumentFilters
from app.platform.auth import current_principal, require_role
from app.platform.http import (
    API_PREFIX,
    ChangeRequest,
    CollectionResponse,
    RequestedPage,
    collection,
    fields_in_body,
    fields_in_path,
)
from app.shared.principal import Principal, Role

DOCUMENTS_PATH = f"{API_PREFIX}/documents"
TAG = "documentos"

_Anyone = Annotated[Principal, Depends(current_principal)]
_Manager = Annotated[Principal, Depends(require_role(Role.OWNER, Role.ADMIN))]

# Nada de lo subido se ejecuta, ni aunque el navegador se empene (SEC-R010).
_NEVER_EXECUTED = {
    "Content-Security-Policy": "default-src 'none'",
    "X-Content-Type-Options": "nosniff",
}

_A_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def _only_the_day(value: object) -> object:
    """Sin esto, Pydantic tambien admitiria una hora a cero, o un numero (DOC-R017)."""
    if not isinstance(value, str) or not _A_DAY.fullmatch(value):
        raise ValueError("una fecha se escribe AAAA-MM-DD")
    return value


# Un dia, sin hora: `AAAA-MM-DD`.
Day = Annotated[date, BeforeValidator(_only_the_day)]

_BINARY = {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}
FILE_RESPONSES: dict[int | str, dict[str, Any]] = {
    200: {"description": "El fichero", "content": _BINARY},
    206: {"description": "La parte que pide `Range`", "content": _BINARY},
}


class DocumentChangeRequest(ChangeRequest):
    # Se pueden omitir, pero no enviar como null. Con `| None` se admitiria.
    title: str = None  # type: ignore[assignment]
    kind: DocumentKind = None  # type: ignore[assignment]
    category_id: str = None  # type: ignore[assignment]
    is_general: bool = None  # type: ignore[assignment]
    brands: list[str] = None  # type: ignore[assignment]
    model_ids: list[str] = None  # type: ignore[assignment]
    is_trashed: bool = None  # type: ignore[assignment]
    # Aqui null si vale: vacia el dato.
    description: str | None = None
    issued_on: Day | None = None
    expires_on: Day | None = None


class FileDescription(BaseModel):
    format: FileFormat
    size_bytes: int
    original_name: str | None


class PreparationResponse(BaseModel):
    state: PreparationState
    # Texto libre en el contrato: apareceran motivos nuevos.
    reason: str | None
    has_text: bool
    is_partial: bool
    has_pdf: bool


class DocumentResponse(BaseModel):
    id: str
    title: str
    kind: DocumentKind
    category_id: str
    description: str | None
    issued_on: date | None
    expires_on: date | None
    is_general: bool
    brands: list[str]
    model_ids: list[str]
    vehicle_ids: list[str]
    file: FileDescription
    is_own: bool
    is_shared: bool
    is_trashed: bool
    preparation: PreparationResponse
    created_at: datetime


class CategoryCountResponse(BaseModel):
    category_id: str
    total: int


def describe_document(
    document: Document, actor: Principal, preparations: Preparations
) -> DocumentResponse:
    return describe_documents([document], actor, preparations)[document.id]


def describe_documents(
    documents: Collection[Document], actor: Principal, preparations: Preparations
) -> Mapping[str, DocumentResponse]:
    """Todos de una vez, para no preguntar como va cada uno."""
    going = preparations.of(actor, documents)
    return {each.id: _describe(each, actor, going[each.id]) for each in documents}


def _describe(document: Document, actor: Principal, preparation: Preparation) -> DocumentResponse:
    """De uno ajeno no se dice como se llamaba el fichero, ni de que taller es (DOC-R010)."""
    is_own, file = document.belongs_to(actor.workshop_id), document.file
    return DocumentResponse(
        id=document.id,
        title=document.title,
        kind=document.kind,
        category_id=document.category_id,
        description=document.description,
        issued_on=document.issued_on,
        expires_on=document.expires_on,
        is_general=document.is_general,
        brands=[brand.name for brand in document.brands],
        model_ids=list(document.model_ids),
        vehicle_ids=list(document.vehicle_ids),
        file=FileDescription(
            format=file.format,
            size_bytes=file.size_bytes,
            original_name=document.original_name if is_own else None,
        ),
        is_own=is_own,
        is_shared=document.is_shared,
        is_trashed=document.is_trashed,
        preparation=PreparationResponse(**asdict(preparation)),
        created_at=document.created_at,
    )


@dataclass(frozen=True)
class RequestedFilters:
    """Con los nombres que llevan en la direccion."""

    category_id: str | None = None
    kind: DocumentKind | None = None
    model_id: str | None = None
    vehicle_id: str | None = None
    own: bool = False
    shared: bool = False
    trashed: bool = False

    def without_category(self) -> DocumentFilters:
        return DocumentFilters(
            kind=self.kind,
            model_id=self.model_id,
            vehicle_id=self.vehicle_id,
            only_own=self.own,
            only_shared=self.shared,
            is_trashed=self.trashed,
        )


def send_file(
    source: Path | bytes, name: str, media_type: str, *, download: bool = False
) -> Response:
    way = "attachment" if download else "inline"
    disposition = f"{way}; filename*=utf-8''{quote(name, safe='')}"
    headers = {**_NEVER_EXECUTED, "Content-Disposition": disposition}
    if isinstance(source, bytes):
        return Response(source, headers=headers, media_type=media_type)
    return FileResponse(source, headers=headers, media_type=media_type)


def create_documents_router(documents: Documents, preparations: Preparations) -> APIRouter:
    router = APIRouter(prefix=DOCUMENTS_PATH, tags=[TAG])

    @router.get("", summary="Documentos de tu taller y compartidos")
    def list_documents(
        actor: _Anyone, asked: Annotated[RequestedFilters, Depends()], page: RequestedPage
    ) -> CollectionResponse[DocumentResponse]:
        found = documents.list_page(actor, asked.category_id, asked.without_category(), page)
        described = describe_documents(found.items, actor, preparations)
        return collection(found, page, lambda each: described[each.id])

    @router.get("/{document_id}", summary="Consultar un documento")
    def get_document(actor: _Anyone, document_id: str) -> DocumentResponse:
        return describe_document(documents.get(actor, document_id), actor, preparations)

    @router.patch("/{document_id}", summary="Corregir, enviar a la papelera o recuperar")
    def change_document(
        actor: _Anyone, document_id: str, body: DocumentChangeRequest
    ) -> DocumentResponse:
        values = body.model_dump(exclude_unset=True)
        # Llegan como las escribe quien corrige: el documento las guarda como salen en la lista.
        brand_names = values.pop("brands", None)
        with fields_in_body({}):
            changed = documents.change(
                actor, document_id, cast(DocumentChanges, values), brand_names
            )
        return describe_document(changed, actor, preparations)

    @router.delete(
        "/{document_id}",
        status_code=HTTPStatus.NO_CONTENT,
        summary="Eliminar para siempre un documento de la papelera",
    )
    def delete_document(actor: _Manager, document_id: str) -> None:
        documents.delete(actor, document_id)

    _add_file(router, documents)
    _add_links(router, documents)
    return router


def create_category_counts_router(documents: Documents) -> APIRouter:
    router = APIRouter(prefix=f"{API_PREFIX}/category-document-counts", tags=[TAG])

    @router.get("", summary="Cuántos documentos tiene cada categoría")
    def count_by_category(
        actor: _Anyone, page: RequestedPage, own: bool = False, shared: bool = False
    ) -> CollectionResponse[CategoryCountResponse]:
        filters = DocumentFilters(only_own=own, only_shared=shared)
        return collection(documents.count_by_category(actor, filters, page), page, _describe_count)

    return router


def _describe_count(count: CategoryCount) -> CategoryCountResponse:
    return CategoryCountResponse(category_id=count.category_id, total=count.total)


def _add_file(router: APIRouter, documents: Documents) -> None:
    @router.get(
        "/{document_id}/file",
        summary="Ver o descargar el fichero",
        response_class=Response,
        responses=FILE_RESPONSES,
    )
    def get_file(actor: _Anyone, document_id: str, download: bool = False) -> Response:
        document, source = documents.open_file(actor, document_id)
        # Un navegador no sabe mostrar un Word: lo descargaria igual, pero con peor nombre.
        download = download or document.file.format.is_office
        return send_file(source, document.file_name, document.file.media_type, download=download)


def _add_links(router: APIRouter, documents: Documents) -> None:
    """Con los demas talleres y con los coches del propio."""
    sharing, vehicle = "/{document_id}/sharing", "/{document_id}/vehicles/{vehicle_id}"

    @router.put(sharing, status_code=HTTPStatus.NO_CONTENT, summary="Compartir un documento")
    def share_document(actor: _Manager, document_id: str) -> None:
        documents.share(actor, document_id)

    @router.delete(sharing, status_code=HTTPStatus.NO_CONTENT, summary="Dejar de compartirlo")
    def unshare_document(actor: _Manager, document_id: str) -> None:
        documents.unshare(actor, document_id)

    @router.put(vehicle, status_code=HTTPStatus.NO_CONTENT, summary="Vincular a un coche")
    def link_vehicle(actor: _Anyone, document_id: str, vehicle_id: str) -> None:
        with fields_in_path():
            documents.link_vehicle(actor, document_id, vehicle_id)

    @router.delete(vehicle, status_code=HTTPStatus.NO_CONTENT, summary="Desvincular de un coche")
    def unlink_vehicle(actor: _Anyone, document_id: str, vehicle_id: str) -> None:
        documents.unlink_vehicle(actor, document_id, vehicle_id)
