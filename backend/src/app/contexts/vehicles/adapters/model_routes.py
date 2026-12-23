"""Rutas de los modelos y sus marcas, comunes a todos los talleres.

Cuelgan de `protected_router`, que exige la sesion. Corregir y borrar exige ademas ser `admin`
(VEH-R005).
"""

from __future__ import annotations

from dataclasses import asdict
from http import HTTPStatus
from typing import Annotated, cast

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict

from app.contexts.vehicles.application.models import Models
from app.contexts.vehicles.domain.vehicle_model import (
    Fuel,
    ModelChanges,
    VehicleKind,
    VehicleModel,
)
from app.contexts.vehicles.ports.repositories import ModelFilters
from app.platform.auth import current_principal, require_role
from app.platform.http import (
    API_PREFIX,
    ChangeRequest,
    CollectionResponse,
    RequestedPage,
    collection,
    fields_in_body,
    fields_in_query,
)
from app.shared.principal import Principal, Role

_Anyone = Annotated[Principal, Depends(current_principal)]
_Admin = Annotated[Principal, Depends(require_role(Role.ADMIN))]


class NewModelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: VehicleKind
    brand: str
    name: str
    year_from: int
    year_to: int | None = None
    fuel: Fuel
    displacement_cc: int | None = None
    power_cv: int | None = None
    engine_code: str | None = None


class ModelChangeRequest(ChangeRequest):
    # Se pueden omitir, pero no enviar como null. Con `| None` se admitiria.
    kind: VehicleKind = None  # type: ignore[assignment]
    brand: str = None  # type: ignore[assignment]
    name: str = None  # type: ignore[assignment]
    year_from: int = None  # type: ignore[assignment]
    fuel: Fuel = None  # type: ignore[assignment]
    # Aqui null si vale: vacia el dato.
    year_to: int | None = None
    displacement_cc: int | None = None
    power_cv: int | None = None
    engine_code: str | None = None


class ModelResponse(BaseModel):
    id: str
    kind: VehicleKind
    brand: str
    name: str
    year_from: int
    year_to: int | None
    fuel: Fuel
    displacement_cc: int | None
    power_cv: int | None
    engine_code: str | None


class BrandResponse(BaseModel):
    name: str


def describe_model(model: VehicleModel) -> ModelResponse:
    return ModelResponse(**asdict(model))


def _describe_brand(brand: str) -> BrandResponse:
    return BrandResponse(name=brand)


def _requested_filters(
    brand: str | None = None,
    kind: VehicleKind | None = None,
    q: Annotated[str, Query(max_length=100)] = "",
) -> ModelFilters:
    return ModelFilters(brand=brand, kind=kind, text=q)


def create_brands_router(models: Models) -> APIRouter:
    router = APIRouter(prefix=f"{API_PREFIX}/vehicle-brands", tags=["vehículos"])

    @router.get("", summary="Marcas con algún modelo")
    def list_brands(page: RequestedPage) -> CollectionResponse[BrandResponse]:
        return collection(models.list_brands(page), page, _describe_brand)

    return router


def create_models_router(models: Models) -> APIRouter:
    router = APIRouter(prefix=f"{API_PREFIX}/vehicle-models", tags=["vehículos"])

    @router.get("", summary="Buscar modelos")
    def list_models(
        filters: Annotated[ModelFilters, Depends(_requested_filters)], page: RequestedPage
    ) -> CollectionResponse[ModelResponse]:
        return collection(models.list_page(filters, page), page, describe_model)

    @router.post("", status_code=HTTPStatus.CREATED, summary="Crear un modelo")
    def create_model(actor: _Anyone, body: NewModelRequest) -> ModelResponse:
        with fields_in_body({}):
            return describe_model(models.create(actor, **body.model_dump()))

    @router.get("/{model_id}", summary="Consultar un modelo")
    def get_model(model_id: str) -> ModelResponse:
        return describe_model(models.get(model_id))

    @router.patch("/{model_id}", summary="Corregir un modelo")
    def change_model(actor: _Admin, model_id: str, body: ModelChangeRequest) -> ModelResponse:
        changes = cast(ModelChanges, body.model_dump(exclude_unset=True))
        with fields_in_body({}):
            return describe_model(models.change(actor, model_id, changes))

    @router.delete(
        "/{model_id}",
        status_code=HTTPStatus.NO_CONTENT,
        summary="Borrar un modelo, pasando sus coches y documentos a otro",
    )
    def delete_model(actor: _Admin, model_id: str, replacement_id: str | None = None) -> None:
        with fields_in_query():
            models.delete(actor, model_id, replacement_id)

    return router
