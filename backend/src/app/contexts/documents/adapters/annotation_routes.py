"""Rutas de las anotaciones de un documento. Cada taller ve solo las suyas (DOC-R006).

Cuelgan de `protected_router`, que exige la sesion. De ella sale el taller (WKS-R002).
"""

from __future__ import annotations

from datetime import datetime
from http import HTTPStatus
from typing import Annotated, cast

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from app.contexts.documents.adapters.document_routes import DOCUMENTS_PATH, TAG
from app.contexts.documents.application.annotations import Annotations, SignedAnnotation
from app.contexts.documents.domain.annotation import AnnotationChanges
from app.platform.auth import current_principal
from app.platform.http import (
    ChangeRequest,
    CollectionResponse,
    RequestedPage,
    collection,
    fields_in_body,
)
from app.shared.principal import Principal

_Anyone = Annotated[Principal, Depends(current_principal)]


class NewAnnotationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    page: int | None = None


class AnnotationChangeRequest(ChangeRequest):
    # Se puede omitir, pero no enviar como null. Con `| None` se admitiria.
    text: str = None  # type: ignore[assignment]
    # Aqui null si vale: quita la pagina.
    page: int | None = None


class AnnotationResponse(BaseModel):
    id: str
    page: int | None
    text: str
    author: str
    is_own: bool
    created_at: datetime
    updated_at: datetime | None


def _describe(signed: SignedAnnotation, actor: Principal) -> AnnotationResponse:
    annotation = signed.annotation
    return AnnotationResponse(
        id=annotation.id,
        page=annotation.page,
        text=annotation.text,
        author=signed.author,
        is_own=annotation.is_written_by(actor),
        created_at=annotation.created_at,
        updated_at=annotation.updated_at,
    )


def create_annotations_router(annotations: Annotations) -> APIRouter:
    router = APIRouter(prefix=f"{DOCUMENTS_PATH}/{{document_id}}/annotations", tags=[TAG])

    @router.get("", summary="Anotaciones de tu taller en un documento")
    def list_annotations(
        actor: _Anyone, document_id: str, page: RequestedPage
    ) -> CollectionResponse[AnnotationResponse]:
        found = annotations.list_page(actor, document_id, page)
        return collection(found, page, lambda signed: _describe(signed, actor))

    @router.post("", status_code=HTTPStatus.CREATED, summary="Escribir una anotación")
    def add_annotation(
        actor: _Anyone, document_id: str, body: NewAnnotationRequest
    ) -> AnnotationResponse:
        with fields_in_body({}):
            added = annotations.add(actor, document_id, text=body.text, page=body.page)
        return _describe(added, actor)

    @router.patch("/{annotation_id}", summary="Corregir una anotación propia")
    def change_annotation(
        actor: _Anyone, document_id: str, annotation_id: str, body: AnnotationChangeRequest
    ) -> AnnotationResponse:
        changes = cast(AnnotationChanges, body.model_dump(exclude_unset=True))
        with fields_in_body({}):
            changed = annotations.change(actor, document_id, annotation_id, changes)
        return _describe(changed, actor)

    @router.delete(
        "/{annotation_id}",
        status_code=HTTPStatus.NO_CONTENT,
        summary="Borrar para siempre una anotación",
    )
    def delete_annotation(actor: _Anyone, document_id: str, annotation_id: str) -> None:
        annotations.delete(actor, document_id, annotation_id)

    return router
