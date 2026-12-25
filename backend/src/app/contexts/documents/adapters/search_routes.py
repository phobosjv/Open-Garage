"""Buscar documentos (SEA-R001).

Es POST aunque no guarda nada: en la direccion, lo que se busca quedaria en el historial del
navegador (SEA-R006).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from app.contexts.documents.adapters.document_routes import (
    DOCUMENTS_PATH,
    TAG,
    DocumentResponse,
    describe_documents,
)
from app.contexts.documents.application.preparations import Preparations
from app.contexts.documents.application.searches import Searches, SearchTerms
from app.contexts.documents.domain.document import DocumentKind
from app.contexts.documents.domain.search import Fit, FoundDocument, Match, MatchSource
from app.contexts.documents.ports.search import DocumentFilters
from app.platform.auth import current_principal
from app.platform.http import (
    API_PREFIX,
    CollectionResponse,
    RequestedPage,
    collection,
    fields_in_body,
)
from app.shared.principal import Principal

_Anyone = Annotated[Principal, Depends(current_principal)]


class DocumentSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str | None = None
    in_text: bool = False
    vehicle_id: str | None = None
    model_id: str | None = None
    year: int | None = None
    category_id: str | None = None
    kind: DocumentKind | None = None
    own: bool = False
    shared: bool = False

    def to_terms(self) -> SearchTerms:
        filters = DocumentFilters(kind=self.kind, only_own=self.own, only_shared=self.shared)
        return SearchTerms(
            text=self.text,
            in_text=self.in_text,
            vehicle_id=self.vehicle_id,
            model_id=self.model_id,
            year=self.year,
            category_id=self.category_id,
            filters=filters,
        )


class InnerSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str


class FragmentResponse(BaseModel):
    text: str
    is_match: bool


class MatchResponse(BaseModel):
    source: MatchSource
    page: int | None
    fragments: list[FragmentResponse]


class FoundDocumentResponse(BaseModel):
    document: DocumentResponse
    fit: Fit | None
    match_count: int
    matches: list[MatchResponse]


class DocumentSearchResponse(CollectionResponse[FoundDocumentResponse]):
    inside_total: int | None


def _describe_match(match: Match) -> MatchResponse:
    fragments = [
        FragmentResponse(text=each.text, is_match=each.is_match) for each in match.fragments
    ]
    return MatchResponse(source=match.source, page=match.page, fragments=fragments)


def _describe(found: FoundDocument, document: DocumentResponse) -> FoundDocumentResponse:
    return FoundDocumentResponse(
        document=document,
        fit=found.fit,
        match_count=found.match_count,
        matches=[_describe_match(match) for match in found.matches],
    )


def create_document_searches_router(searches: Searches, preparations: Preparations) -> APIRouter:
    router = APIRouter(prefix=f"{API_PREFIX}/document-searches", tags=[TAG])

    @router.post("", summary="Buscar entre los documentos de tu taller y los compartidos")
    def search_documents(
        actor: _Anyone, body: DocumentSearchRequest, page: RequestedPage
    ) -> DocumentSearchResponse:
        with fields_in_body({}):
            findings = searches.find(actor, body.to_terms(), page)
        found = findings.found
        documents = describe_documents([each.document for each in found.items], actor, preparations)
        items = [_describe(each, documents[each.document.id]) for each in found.items]
        return DocumentSearchResponse(
            items=items,
            total=found.total,
            limit=page.limit,
            offset=page.offset,
            inside_total=findings.inside_total,
        )

    return router


def create_inner_searches_router(searches: Searches) -> APIRouter:
    router = APIRouter(prefix=f"{DOCUMENTS_PATH}/{{document_id}}/searches", tags=[TAG])

    @router.post("", summary="Buscar dentro de un documento y en tus anotaciones")
    def search_inside_document(
        actor: _Anyone, document_id: str, body: InnerSearchRequest, page: RequestedPage
    ) -> CollectionResponse[MatchResponse]:
        with fields_in_body({}):
            found = searches.find_inside(actor, document_id, body.text, page)
        return collection(found, page, _describe_match)

    return router
