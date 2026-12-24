"""Rutas de la preparacion de un documento. Como va cada uno sale en el propio documento."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.contexts.documents.adapters.document_routes import (
    DOCUMENTS_PATH,
    TAG,
    DocumentResponse,
    describe_document,
)
from app.contexts.documents.application.preparations import Preparations
from app.platform.auth import current_principal
from app.shared.principal import Principal

_Anyone = Annotated[Principal, Depends(current_principal)]


def create_preparation_router(preparations: Preparations) -> APIRouter:
    router = APIRouter(prefix=DOCUMENTS_PATH, tags=[TAG])

    @router.post("/{document_id}/retries", summary="Volver a preparar uno que ha fallado")
    def retry_document(actor: _Anyone, document_id: str) -> DocumentResponse:
        return describe_document(preparations.retry(actor, document_id), actor, preparations)

    return router
