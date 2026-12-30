"""Rutas de los avisos de lo que caduca (DOC-R018, DOC-R019).

Cuelgan de `protected_router`, que exige la sesion. De ella sale el taller (WKS-R002).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.contexts.documents.adapters.document_routes import (
    DOCUMENTS_PATH,
    TAG,
    DocumentResponse,
    describe_documents,
)
from app.contexts.documents.application.documents import Documents, ExpiringDocument
from app.contexts.documents.application.preparations import Preparations
from app.contexts.documents.domain.dates import ExpiryNotice
from app.platform.auth import current_principal
from app.platform.http import API_PREFIX, CollectionResponse, RequestedPage, collection
from app.shared.principal import Principal

_Anyone = Annotated[Principal, Depends(current_principal)]


class ExpiryNoticeResponse(BaseModel):
    notice: ExpiryNotice | None


class NoticedCarResponse(BaseModel):
    id: str
    alias: str


class ExpiringDocumentResponse(BaseModel):
    document: DocumentResponse
    notice: ExpiryNotice
    vehicles: list[NoticedCarResponse]


def create_expiry_router(documents: Documents, preparations: Preparations) -> APIRouter:
    router = APIRouter(tags=[TAG])

    @router.get(f"{API_PREFIX}/expiring-documents", summary="Lo que caduca pronto o ha caducado")
    def list_expiring(
        actor: _Anyone, page: RequestedPage, vehicle_id: str | None = None
    ) -> CollectionResponse[ExpiringDocumentResponse]:
        found = documents.expiring(actor, page, vehicle_id)
        described = describe_documents([each.document for each in found.items], actor, preparations)
        return collection(found, page, lambda each: _describe(each, described[each.document.id]))

    @router.get(
        f"{DOCUMENTS_PATH}/{{document_id}}/expiry-notice",
        summary="Si un documento avisa de que caduca",
    )
    def get_expiry_notice(actor: _Anyone, document_id: str) -> ExpiryNoticeResponse:
        return ExpiryNoticeResponse(notice=documents.expiry_notice(actor, document_id))

    return router


def _describe(expiring: ExpiringDocument, document: DocumentResponse) -> ExpiringDocumentResponse:
    return ExpiringDocumentResponse(
        document=document,
        notice=expiring.notice,
        vehicles=[NoticedCarResponse(id=car.id, alias=car.alias) for car in expiring.vehicles],
    )
