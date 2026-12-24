"""Rutas de los coches del taller.

Cuelgan de `protected_router`, que exige la sesion. De ella sale el taller (WKS-R002).
"""

from __future__ import annotations

from datetime import datetime
from http import HTTPStatus
from pathlib import PurePosixPath
from typing import Annotated, cast

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from app.contexts.vehicles.adapters.model_routes import ModelResponse, describe_model
from app.contexts.vehicles.application.units import Units, UnitWithModel
from app.contexts.vehicles.domain.vehicle_unit import UnitChanges, VehicleUnit
from app.contexts.vehicles.ports.repositories import UnitFilters
from app.platform.auth import current_principal, require_role
from app.platform.http import (
    API_PREFIX,
    ChangeRequest,
    CollectionResponse,
    RequestedPage,
    collection,
    fields_in_body,
)
from app.shared.principal import Principal, Role

VEHICLES_PATH = f"{API_PREFIX}/vehicles"
TAG = "vehículos"

_VERSION_LENGTH = 8

_Anyone = Annotated[Principal, Depends(current_principal)]
_Manager = Annotated[Principal, Depends(require_role(Role.OWNER, Role.ADMIN))]


class NewVehicleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alias: str
    model_id: str
    plate: str | None = None
    vin: str | None = None
    year: int | None = None
    mileage_km: int | None = None
    color: str | None = None
    notes: str | None = None
    customer_id: str | None = None


class VehicleChangeRequest(ChangeRequest):
    # Se pueden omitir, pero no enviar como null. Con `| None` se admitiria.
    alias: str = None  # type: ignore[assignment]
    model_id: str = None  # type: ignore[assignment]
    is_archived: bool = None  # type: ignore[assignment]
    # Aqui null si vale: vacia el dato.
    plate: str | None = None
    vin: str | None = None
    year: int | None = None
    mileage_km: int | None = None
    color: str | None = None
    notes: str | None = None
    customer_id: str | None = None


class VehicleSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str


class VehicleResponse(BaseModel):
    id: str
    alias: str
    model: ModelResponse
    plate: str | None
    vin: str | None
    year: int | None
    mileage_km: int | None
    color: str | None
    notes: str | None
    customer_id: str | None
    photo_url: str | None
    is_archived: bool
    created_at: datetime


def _photo_url(unit: VehicleUnit) -> str | None:
    """Cambia con cada foto: asi el navegador puede guardarla sin mostrar nunca la anterior."""
    if unit.photo_path is None:
        return None
    version = PurePosixPath(unit.photo_path).stem[:_VERSION_LENGTH]
    return f"{VEHICLES_PATH}/{unit.id}/photo?v={version}"


def describe_vehicle(found: UnitWithModel) -> VehicleResponse:
    unit = found.unit
    return VehicleResponse(
        id=unit.id,
        alias=unit.alias,
        model=describe_model(found.model),
        plate=unit.plate,
        vin=unit.vin,
        year=unit.year,
        mileage_km=unit.mileage_km,
        color=unit.color,
        notes=unit.notes,
        customer_id=unit.customer_id,
        photo_url=_photo_url(unit),
        is_archived=unit.is_archived,
        created_at=unit.created_at,
    )


def _requested_filters(
    archived: bool = False, model_id: str | None = None, customer_id: str | None = None
) -> UnitFilters:
    return UnitFilters(is_archived=archived, model_id=model_id, customer_id=customer_id)


def create_vehicles_router(units: Units) -> APIRouter:
    router = APIRouter(prefix=VEHICLES_PATH, tags=[TAG])

    @router.get("", summary="Coches de tu taller")
    def list_vehicles(
        actor: _Anyone,
        filters: Annotated[UnitFilters, Depends(_requested_filters)],
        page: RequestedPage,
    ) -> CollectionResponse[VehicleResponse]:
        return collection(units.list_page(actor, filters, page), page, describe_vehicle)

    @router.post("", status_code=HTTPStatus.CREATED, summary="Dar de alta un coche")
    def create_vehicle(actor: _Anyone, body: NewVehicleRequest) -> VehicleResponse:
        with fields_in_body({}):
            return describe_vehicle(units.create(actor, **body.model_dump()))

    @router.get("/{vehicle_id}", summary="Consultar un coche")
    def get_vehicle(actor: _Anyone, vehicle_id: str) -> VehicleResponse:
        return describe_vehicle(units.get(actor, vehicle_id))

    @router.patch("/{vehicle_id}", summary="Modificar, archivar o recuperar un coche")
    def change_vehicle(
        actor: _Anyone, vehicle_id: str, body: VehicleChangeRequest
    ) -> VehicleResponse:
        changes = cast(UnitChanges, body.model_dump(exclude_unset=True))
        with fields_in_body({}):
            return describe_vehicle(units.change(actor, vehicle_id, changes))

    @router.delete(
        "/{vehicle_id}",
        status_code=HTTPStatus.NO_CONTENT,
        summary="Eliminar para siempre un coche archivado",
    )
    def delete_vehicle(actor: _Manager, vehicle_id: str) -> None:
        units.delete(actor, vehicle_id)

    return router


def create_vehicle_searches_router(units: Units) -> APIRouter:
    """Es POST porque una matricula en la direccion quedaria en el historial (SEA-R006)."""
    router = APIRouter(prefix=f"{API_PREFIX}/vehicle-searches", tags=[TAG])

    @router.post("", summary="Buscar entre los coches de tu taller")
    def search_vehicles(
        actor: _Anyone, body: VehicleSearchRequest, page: RequestedPage
    ) -> CollectionResponse[VehicleResponse]:
        with fields_in_body({}):
            return collection(units.search(actor, body.text, page), page, describe_vehicle)

    return router
