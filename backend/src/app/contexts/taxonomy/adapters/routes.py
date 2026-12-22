"""Rutas del arbol de categorias.

Cuelgan de `protected_router`, que exige la sesion. Para cambiarlo se exige ademas ser `admin`
(TAX-R003).
"""

from __future__ import annotations

from http import HTTPStatus
from typing import Annotated, Self

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, model_validator

from app.contexts.taxonomy.application.categories import Categories
from app.contexts.taxonomy.domain.category import Category, Destination
from app.platform.auth import require_role
from app.platform.http import (
    API_PREFIX,
    CollectionResponse,
    RequestedPage,
    collection,
    fields_in_body,
)
from app.shared.principal import Principal, Role

_Admin = Annotated[Principal, Depends(require_role(Role.ADMIN))]


class NewCategoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    parent_id: str | None = None


class CategoryChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Se puede omitir, pero no enviar como null. Con `str | None` se admitiria.
    name: str = None  # type: ignore[assignment]
    # Aqui null si vale: pasa a ser principal.
    parent_id: str | None = None

    @model_validator(mode="after")
    def _says_what_to_change(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("no se indica ningun cambio")
        return self

    @property
    def destination(self) -> Destination | None:
        return Destination(self.parent_id) if "parent_id" in self.model_fields_set else None


class CategoryResponse(BaseModel):
    id: str
    name: str
    parent_id: str | None
    is_system: bool


def _describe(category: Category) -> CategoryResponse:
    return CategoryResponse(
        id=category.id,
        name=category.name,
        parent_id=category.parent_id,
        is_system=category.is_system,
    )


def create_categories_router(categories: Categories) -> APIRouter:
    router = APIRouter(prefix=f"{API_PREFIX}/categories", tags=["categorías"])

    @router.get("", summary="Árbol de categorías")
    def list_categories(page: RequestedPage) -> CollectionResponse[CategoryResponse]:
        return collection(categories.list_page(page), page, _describe)

    @router.post("", status_code=HTTPStatus.CREATED, summary="Crear una categoría")
    def create_category(actor: _Admin, body: NewCategoryRequest) -> CategoryResponse:
        with fields_in_body({}):
            return _describe(categories.create(actor, body.name, body.parent_id))

    @router.patch("/{category_id}", summary="Renombrar o mover una categoría")
    def change_category(
        actor: _Admin, category_id: str, body: CategoryChangeRequest
    ) -> CategoryResponse:
        with fields_in_body({}):
            return _describe(categories.change(actor, category_id, body.name, body.destination))

    @router.delete(
        "/{category_id}",
        status_code=HTTPStatus.NO_CONTENT,
        summary="Borrar una categoría vacía",
    )
    def delete_category(actor: _Admin, category_id: str) -> None:
        categories.delete(actor, category_id)

    return router
