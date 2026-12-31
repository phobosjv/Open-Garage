"""El estado del sistema por HTTP. Solo el `admin` (system_contracts.md)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.contexts.ops.application.system import SystemReport, SystemStatus
from app.contexts.ops.domain.system import Disk, ServiceStatus
from app.platform.auth import require_role
from app.platform.http import API_PREFIX
from app.shared.principal import Principal, Role

_Admin = Annotated[Principal, Depends(require_role(Role.ADMIN))]


class DatabaseResponse(BaseModel):
    revision: str | None
    up_to_date: bool


class DiskResponse(BaseModel):
    holds: list[str]
    # Texto libre en el contrato, como los motivos: podria haber estados nuevos.
    state: str
    free_bytes: int | None
    total_bytes: int | None


class ServiceResponse(BaseModel):
    name: str
    state: str
    last_seen_at: datetime | None


class SystemStatusResponse(BaseModel):
    version: str
    database: DatabaseResponse
    disks: list[DiskResponse]
    services: list[ServiceResponse]


def create_system_status_router(system_status: SystemStatus) -> APIRouter:
    router = APIRouter(prefix=API_PREFIX, tags=["sistema"])

    @router.get("/system-status", summary="El espacio, los servicios en marcha y la versión")
    def get_system_status(actor: _Admin) -> SystemStatusResponse:
        return _describe(system_status.check(actor))

    return router


def _describe(report: SystemReport) -> SystemStatusResponse:
    return SystemStatusResponse(
        version=report.version,
        database=DatabaseResponse(
            revision=report.database.revision, up_to_date=report.database.up_to_date
        ),
        disks=[_disk(disk) for disk in report.disks],
        services=[_service(service) for service in report.services],
    )


def _disk(disk: Disk) -> DiskResponse:
    usage = disk.usage
    return DiskResponse(
        holds=[place.value for place in disk.holds],
        state=disk.state.value,
        free_bytes=None if usage is None else usage.free_bytes,
        total_bytes=None if usage is None else usage.total_bytes,
    )


def _service(status: ServiceStatus) -> ServiceResponse:
    return ServiceResponse(
        name=status.service.value, state=status.state.value, last_seen_at=status.last_seen_at
    )
