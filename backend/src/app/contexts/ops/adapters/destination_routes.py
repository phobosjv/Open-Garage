"""Conectar, cambiar y desconectar el destino de las copias, subir a el y traer de el. Solo el
`admin` (ADR-0025).

`PUT` y `DELETE /backup-destination`, `POST /backup-uploads` y
`POST /remote-backups/{backup_id}/fetches`, en ops_contracts.md.
"""

from __future__ import annotations

from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app.contexts.ops.adapters.routes import RequestResponse, describe_request, usable_target
from app.contexts.ops.application.destinations import ManageDestination
from app.contexts.ops.application.fetching import FetchBackup
from app.platform.auth import require_role
from app.platform.http import API_PREFIX, fields_in_body
from app.shared.principal import Principal, Role

_Admin = Annotated[Principal, Depends(require_role(Role.ADMIN))]


class DestinationRequest(BaseModel):
    """Plano, con `kind`: un dato del otro tipo de destino se rechaza en su campo.

    Los topes de aqui solo cortan lo desmedido. Las reglas de cada dato, en el dominio.
    """

    model_config = ConfigDict(extra="forbid")

    kind: Annotated[str, Field(max_length=16)]
    endpoint: Annotated[str | None, Field(max_length=512)] = None
    region: Annotated[str | None, Field(max_length=64)] = None
    bucket: Annotated[str | None, Field(max_length=128)] = None
    # repr=False: si algun dia se registra la peticion, los secretos no van en ella (SEC-R015).
    access_key_id: Annotated[str | None, Field(max_length=512, repr=False)] = None
    secret_access_key: Annotated[str | None, Field(max_length=512, repr=False)] = None
    host: Annotated[str | None, Field(max_length=512)] = None
    port: Annotated[int | None, Field(strict=True)] = None
    user: Annotated[str | None, Field(max_length=256)] = None
    password: Annotated[str | None, Field(max_length=512, repr=False)] = None
    folder: Annotated[str | None, Field(max_length=512)] = None
    host_key: Annotated[str | None, Field(max_length=32768)] = None


def create_destination_router(destinations: ManageDestination) -> APIRouter:
    router = APIRouter(prefix=API_PREFIX, tags=["copias"])

    @router.put(
        "/backup-destination",
        status_code=HTTPStatus.ACCEPTED,
        summary="Conectar un destino fuera del servidor, o cambiarlo: lo prueba `copias`",
    )
    def connect_destination(actor: _Admin, body: DestinationRequest) -> RequestResponse:
        values = body.model_dump(exclude={"kind"})
        with usable_target(), fields_in_body({}):
            request = destinations.request_connect(actor, body.kind, values)
        return describe_request(request)

    @router.delete(
        "/backup-destination",
        status_code=HTTPStatus.NO_CONTENT,
        summary="Desconectar el destino. En él no se borra nada",
    )
    def disconnect_destination(actor: _Admin) -> None:
        with usable_target():
            destinations.disconnect(actor)

    @router.post(
        "/backup-uploads",
        status_code=HTTPStatus.ACCEPTED,
        summary="Subir al destino ahora lo que aún no está allí",
    )
    def request_upload(actor: _Admin) -> RequestResponse:
        with usable_target():
            return describe_request(destinations.request_upload(actor))

    return router


def create_remote_backups_router(fetches: FetchBackup) -> APIRouter:
    router = APIRouter(prefix=API_PREFIX, tags=["copias"])

    @router.post(
        "/remote-backups/{backup_id}/fetches",
        status_code=HTTPStatus.ACCEPTED,
        summary="Traer al servidor una copia del destino: la trae `copias`",
    )
    def request_fetch(actor: _Admin, backup_id: str) -> RequestResponse:
        with usable_target():
            return describe_request(fetches.request(actor, backup_id))

    return router
