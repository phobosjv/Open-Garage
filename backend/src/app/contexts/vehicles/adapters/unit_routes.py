"""Rutas de los coches del taller.

Cuelgan de `protected_router`, que exige la sesion. De ella sale el taller (WKS-R002).
"""

from __future__ import annotations

from datetime import datetime
from http import HTTPStatus
from typing import Annotated, cast

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from app.contexts.vehicles.adapters.model_routes import ModelResponse, describe_model
from app.contexts.vehicles.application.units import Units, UnitWithModel
from app.contexts.vehicles.domain.vehicle_unit import UnitChanges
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
    is_archived: bool
    created_at: datetime


def _describe(found: UnitWithModel) -> VehicleResponse:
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
        is_archived=unit.is_archived,
        created_at=unit.created_at,
    )


def _requested_filters(
    archived: bool = False, model_id: str | None = None, customer_id: str | None = None
) -> UnitFilters:
    return UnitFilters(is_archived=archived, model_id=model_id, customer_id=customer_id)


def create_vehicles_router(units: Units) -> APIRouter:
    router = APIRouter(prefix=f"{API_PREFIX}/vehicles", tags=["vehículos"])

    @router.get("", summary="Coches de tu taller")
    def list_vehicles(
        actor: _Anyone,
        filters: Annotated[UnitFilters, Depends(_requested_filters)],
        page: RequestedPage,
    ) -> CollectionResponse[VehicleResponse]:
        return collection(units.list_page(actor, filters, page), page, _describe)

    @router.post("", status_code=HTTPStatus.CREATED, summary="Dar de alta un coche")
    def create_vehicle(actor: _Anyone, body: NewVehicleRequest) -> VehicleResponse:
        with fields_in_body({}):
            return _describe(units.create(actor, **body.model_dump()))

    @router.get("/{vehicle_id}", summary="Consultar un coche")
    def get_vehicle(actor: _Anyone, vehicle_id: str) -> VehicleResponse:
        return _describe(units.get(actor, vehicle_id))

    @router.patch("/{vehicle_id}", summary="Modificar, archivar o recuperar un coche")
    def change_vehicle(
        actor: _Anyone, vehicle_id: str, body: VehicleChangeRequest
    ) -> VehicleResponse:
        changes = cast(UnitChanges, body.model_dump(exclude_unset=True))
        with fields_in_body({}):
            return _describe(units.change(actor, vehicle_id, changes))

    @router.delete(
        "/{vehicle_id}",
        status_code=HTTPStatus.NO_CONTENT,
        summary="Eliminar para siempre un coche archivado",
    )
    def delete_vehicle(actor: _Manager, vehicle_id: str) -> None:
        units.delete(actor, vehicle_id)

    return router
