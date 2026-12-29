"""Rutas de las copias de seguridad. Todas, solo el `admin` (ops_contracts.md)."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from app.contexts.ops.application.exporting import CurrentExport, ExportBackup
from app.contexts.ops.application.panel import BackupPanel, BackupStatus, ListedBackup
from app.contexts.ops.domain.backup import BackupFailedError, FailureReason
from app.contexts.ops.domain.destination import FOLDER, Destination
from app.contexts.ops.domain.request import BackupRequest
from app.platform.auth import require_role
from app.platform.http import API_PREFIX, CollectionResponse, collection, fields_in_body
from app.shared.errors import ServiceUnavailableError, StorageFullError
from app.shared.pagination import Page
from app.shared.principal import Principal, Role

_Admin = Annotated[Principal, Depends(require_role(Role.ADMIN))]


def _backups_page(
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page:
    return Page(limit, offset)


_BackupsPage = Annotated[Page, Depends(_backups_page)]


class RestorationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # repr=False: si algun dia se registra la peticion, la contrasena no va en ella (SEC-R001).
    password: Annotated[str, Field(max_length=512, repr=False)]
    confirmation: Annotated[str, Field(max_length=64)]


class RequestResponse(BaseModel):
    id: str
    kind: str
    status: str
    # Texto libre en el contrato: apareceran motivos nuevos.
    reason: str | None
    backup_id: str | None
    requested_at: datetime
    finished_at: datetime | None


class BackupResponse(BaseModel):
    id: str
    label: str
    origin: str
    bytes: int | None
    in_drive: bool
    expires_at: datetime | None


class LastBackupResponse(BaseModel):
    id: str
    label: str
    bytes: int | None


class DestinationResponse(BaseModel):
    connected: bool
    # Con valor por defecto, porque llegaron despues: asi no son obligatorios en el contrato.
    kind: str | None = None
    host: str | None = None
    path: str | None = None  # el bucket o la carpeta
    folder: str
    last_upload_at: datetime | None
    last_failure_at: datetime | None
    last_failure_reason: str | None
    remote_backups: list[str]


class LastFailureResponse(BaseModel):
    kind: str
    reason: str
    at: datetime


class ExportResponse(BaseModel):
    backup_id: str
    label: str
    file_name: str
    bytes: int
    expires_at: datetime


class StatusResponse(BaseModel):
    has_key: bool
    key_changed: bool
    free_bytes: int
    next_daily_at: datetime
    last_backup: LastBackupResponse | None
    destination: DestinationResponse
    requests: list[RequestResponse]
    last_failure: LastFailureResponse | None


def describe_request(request: BackupRequest) -> RequestResponse:
    return RequestResponse(
        id=request.id,
        kind=request.kind.value,
        status=request.status.value,
        reason=None if request.reason is None else request.reason.value,
        backup_id=request.backup_id,
        requested_at=request.requested_at,
        finished_at=request.finished_at,
    )


def _backup(listed: ListedBackup) -> BackupResponse:
    return BackupResponse(
        id=listed.backup.id,
        label=listed.label,
        origin=listed.backup.origin.value,
        bytes=listed.bytes,
        in_drive=listed.in_drive,
        expires_at=listed.backup.expires_at,
    )


def _last_failure(request: BackupRequest | None) -> LastFailureResponse | None:
    if request is None or request.reason is None or request.finished_at is None:
        return None
    return LastFailureResponse(
        kind=request.kind.value, reason=request.reason.value, at=request.finished_at
    )


def _status(backups: BackupStatus) -> StatusResponse:
    latest = backups.last_backup
    return StatusResponse(
        has_key=backups.has_key,
        key_changed=backups.key_changed,
        free_bytes=backups.free_bytes,
        next_daily_at=backups.next_daily_at,
        last_backup=None
        if latest is None
        else LastBackupResponse(id=latest.backup.id, label=latest.label, bytes=latest.bytes),
        destination=_destination(backups.destination, backups.remote_backups),
        requests=[describe_request(request) for request in backups.requests],
        last_failure=_last_failure(backups.last_failure),
    )


def _destination(destination: Destination, remote_backups: Sequence[str]) -> DestinationResponse:
    """Donde esta y que copias hay alli, nunca sus datos de acceso (OPS-R007)."""
    place = destination.place
    reason = destination.last_failure_reason
    return DestinationResponse(
        connected=destination.connected,
        kind=None if place is None else place.kind.value,
        host=None if place is None else place.host,
        path=None if place is None else place.path,
        folder=FOLDER,
        last_upload_at=destination.last_upload_at,
        last_failure_at=destination.last_failure_at,
        last_failure_reason=None if reason is None else reason.value,
        remote_backups=list(remote_backups),
    )


def _export(current: CurrentExport) -> ExportResponse:
    return ExportResponse(
        backup_id=current.export.backup.id,
        label=current.label,
        file_name=current.path.name,
        bytes=current.export.bytes,
        expires_at=current.export.expires_at,
    )


@contextmanager
def usable_target() -> Iterator[None]:
    """La carpeta de las copias puede estar en otro disco, y ese disco puede no estar."""
    try:
        yield
    except BackupFailedError as failure:
        if failure.reason is FailureReason.STORAGE_FULL:
            raise StorageFullError("el encargo") from failure
        raise ServiceUnavailableError(
            "No se puede usar la carpeta de las copias. Mira si su disco está conectado.",
            {"reason": failure.reason.value},
        ) from failure


def create_backups_router(panel: BackupPanel, exports: ExportBackup) -> APIRouter:
    router = APIRouter(prefix=API_PREFIX, tags=["copias"])

    @router.get("/backup-status", summary="El estado de las copias")
    def get_status(actor: _Admin) -> StatusResponse:
        with usable_target():
            return _status(panel.status(actor))

    @router.get("/backups", summary="Las copias del servidor, la más reciente primero")
    def list_backups(actor: _Admin, page: _BackupsPage) -> CollectionResponse[BackupResponse]:
        with usable_target():
            return collection(panel.list_backups(actor, page), page, _backup)

    @router.post("/backups", status_code=status.HTTP_202_ACCEPTED, summary="Hacer una copia ahora")
    def request_backup(actor: _Admin) -> RequestResponse:
        with usable_target():
            return describe_request(panel.request_backup(actor))

    @router.post(
        "/backups/{backup_id}/restorations",
        status_code=status.HTTP_202_ACCEPTED,
        summary="Restaurar una copia",
    )
    def request_restore(actor: _Admin, backup_id: str, body: RestorationRequest) -> RequestResponse:
        with usable_target(), fields_in_body({}):
            restore = panel.request_restore(
                actor, backup_id, password=body.password, confirmation=body.confirmation
            )
        return describe_request(restore)

    @router.post(
        "/backups/{backup_id}/exports",
        status_code=status.HTTP_202_ACCEPTED,
        summary="Exportar una copia, cifrada",
    )
    def request_export(actor: _Admin, backup_id: str) -> RequestResponse:
        with usable_target():
            return describe_request(exports.request(actor, backup_id))

    @router.get("/backup-exports/current", summary="La última exportación")
    def get_export(actor: _Admin) -> ExportResponse:
        with usable_target():
            return _export(exports.current(actor))

    @router.get(
        "/backup-exports/current/file",
        summary="Descargar la última exportación",
        response_class=FileResponse,
    )
    def download_export(actor: _Admin) -> FileResponse:
        with usable_target():
            current = exports.download(actor)
        return FileResponse(
            current.path,
            media_type="application/octet-stream",
            filename=current.path.name,
            headers={"Cache-Control": "no-store"},
        )

    @router.get("/backup-requests/{request_id}", summary="Cómo va un encargo")
    def get_request(actor: _Admin, request_id: str) -> RequestResponse:
        with usable_target():
            return describe_request(panel.request(actor, request_id))

    return router
