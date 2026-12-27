"""Importar por HTTP: subir un fichero exportado (ops_contracts.md, «Endpoints HTTP»).

AC-008, AC-208, AC-209, AC-210 y AC-301. El servidor esta en la hora de Madrid.
"""

from __future__ import annotations

import asyncio
import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from documents_support import assert_refused
from fastapi import FastAPI
from fastapi.testclient import TestClient
from identity_support import FakeClock
from pydantic import SecretStr
from starlette.types import Message

from app.config import Settings
from app.container import Container
from app.contexts.identity.domain.account import Account
from app.contexts.ops.domain.backup import Backup, BackupOrigin

pytestmark = pytest.mark.usefixtures("no_initial_models")

needs_rclone = pytest.mark.skipif(
    shutil.which("rclone") is None, reason="Falta rclone, que trae la imagen de copias"
)

KEY = "una clave inventada para las pruebas, larga"
IMPORTS = "/api/v1/backup-imports"
ENCRYPTED = b"RCLONE\x00\x00" + b" y lo que sigue, inventado"
BOUNDARY = "limite-inventado"

SignIn = Callable[..., TestClient]


@pytest.fixture
def settings(settings: Settings) -> Settings:
    return settings.model_copy(
        update={"tz": "Europe/Madrid", "backup_encryption_key": SecretStr(KEY)}
    )


@pytest.fixture
def admin(signed_in: SignIn, ana: Account) -> TestClient:
    return signed_in(ana.username)


@pytest.fixture
def lola(signed_in: SignIn, add_account: Callable[..., Account], paco: Account) -> TestClient:
    """Una cuenta `user` del taller de Paco."""
    add_account(paco.workshop_id, "lola")
    return signed_in("lola")


@pytest.fixture
def keyless(app_container: Container) -> None:
    """Antes de crear la aplicacion: sin clave en el servidor."""
    update = {"backup_encryption_key": None}
    app_container.settings = app_container.settings.model_copy(update=update)


def upload(browser: TestClient, content: bytes, field: str = "file") -> Any:  # Any: Response
    return browser.post(IMPORTS, files={field: ("open-garage.tar.bin", content)})


def inbox(container: Container) -> list[str]:
    folder = container.settings.backup_target_path / "entrada"
    return sorted(path.name for path in folder.iterdir()) if folder.is_dir() else []


def audited(container: Container) -> list[tuple[str, str, str | None]]:
    query = sa.text(
        "SELECT action, target_id, actor_account_id FROM audit_log"
        " WHERE action LIKE 'backup.%' ORDER BY rowid"
    )
    with container.session_factory() as session:
        return [(row[0], row[1], row[2]) for row in session.execute(query)]


@pytest.mark.parametrize("who", ["owner", "lola"])
def test_only_the_admin(request: pytest.FixtureRequest, app_container: Container, who: str) -> None:
    """AC-301 y WKS-R005: lleva los datos de todos los talleres."""
    browser: TestClient = request.getfixturevalue(who)

    assert_refused(upload(browser, ENCRYPTED), 403)
    assert inbox(app_container) == []


@needs_rclone
def test_the_admin_imports_and_copias_makes_it_a_backup(
    admin: TestClient, app_container: Container, ana: Account, clock: FakeClock, tmp_path: Path
) -> None:
    """AC-008: el encargo, y al hacerlo `copias`, una copia importada que caduca a los 2 dias."""
    original = app_container.take_backup.run(BackupOrigin.DAILY, clock())
    exported = app_container.export_packer.pack(original, tmp_path).read_bytes()

    asked = upload(admin, exported)

    assert asked.status_code == 202, asked.text
    assert (asked.json()["kind"], asked.json()["status"]) == ("import", "pending")
    assert inbox(app_container) == ["importacion.tar.bin"]

    clock.advance(minutes=5)
    done = app_container.serve_requests.run_next()

    assert done is not None
    imported = Backup(BackupOrigin.IMPORTED, clock())
    assert (done.status.value, done.backup_id) == ("done", imported.id)
    listed = admin.get("/api/v1/backups").json()["items"]
    assert listed[0] == {
        "id": imported.id,
        "label": "2026-12-22 11:05",
        "origin": "imported",
        "bytes": listed[1]["bytes"],
        "in_drive": False,
        "expires_at": "2026-12-24T10:05:00Z",
    }
    assert audited(app_container)[-1] == ("backup.imported", imported.id, ana.id)
    assert inbox(app_container) == []


def test_what_is_not_an_export_is_refused_without_writing_it(
    admin: TestClient, app_container: Container
) -> None:
    """AC-209 y API-R005: se mira como empieza antes de escribirlo."""
    refused = upload(admin, b"%PDF-1.7 un documento inventado")

    assert_refused(refused, 422, fields=["body.file"])
    assert inbox(app_container) == []


@pytest.mark.parametrize(
    "files",
    [
        pytest.param({"archivo": ("a.tar.bin", ENCRYPTED)}, id="other_field"),
        pytest.param([("file", ("a.tar.bin", ENCRYPTED)), ("file", ("b", ENCRYPTED))], id="two"),
    ],
)
def test_a_form_with_more_than_the_file_is_refused(
    admin: TestClient, app_container: Container, files: Any
) -> None:
    assert_refused(admin.post(IMPORTS, files=files), 422, fields=["body"])
    assert inbox(app_container) == []


def test_without_a_form_or_a_file_it_is_refused(admin: TestClient) -> None:
    assert_refused(admin.post(IMPORTS, content=ENCRYPTED), 422, fields=["body"])
    empty = admin.post(
        IMPORTS,
        content=f"--{BOUNDARY}--\r\n".encode(),
        headers={"Content-Type": f"multipart/form-data; boundary={BOUNDARY}"},
    )
    assert_refused(empty, 422, fields=["body.file"])


@pytest.mark.usefixtures("keyless")
def test_without_a_key_it_is_refused(admin: TestClient, app_container: Container) -> None:
    """AC-208."""
    refused = upload(admin, ENCRYPTED)

    assert_refused(refused, 409)
    assert "clave" in refused.json()["error"]["message"]
    assert inbox(app_container) == []


def test_while_a_file_waits_another_is_refused(admin: TestClient, app_container: Container) -> None:
    assert upload(admin, ENCRYPTED).status_code == 202

    assert_refused(upload(admin, ENCRYPTED + b" otro"), 409)
    assert inbox(app_container) == ["importacion.tar.bin"]


# --- Lo que se rechaza sin recibirlo


def _start_upload(app: FastAPI, browser: TestClient, size: str | None) -> tuple[int, Any]:
    """Sin pasar por TestClient, que siempre envia la peticion entera. No se le da nada."""

    async def receive() -> Message:
        raise AssertionError("ha leido el fichero")

    sent = list[Message]()

    async def send(message: Message) -> None:
        sent.append(message)

    headers = {
        "Content-Type": f"multipart/form-data; boundary={BOUNDARY}",
        "Cookie": f"session={browser.cookies['session']}",
    } | ({} if size is None else {"Content-Length": size})
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "POST",
        "scheme": "https",
        "path": IMPORTS,
        "raw_path": IMPORTS.encode(),
        "query_string": b"",
        "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
        "client": ("127.0.0.1", 1),
        "server": ("testserver", 443),
    }
    asyncio.run(app(scope, receive, send))
    body = b"".join(message.get("body", b"") for message in sent[1:])
    return sent[0]["status"], json.loads(body)["error"]


@pytest.mark.parametrize(
    ("size", "status", "code"),
    [
        pytest.param(str(10**15), 507, "storage_full", id="too_big"),
        pytest.param(None, 411, "validation_error", id="unknown_size"),
        pytest.param("-1", 411, "validation_error", id="wrong_size"),
    ],
)
def test_what_cannot_be_imported_is_refused_before_receiving_it(
    app: FastAPI,
    admin: TestClient,
    app_container: Container,
    size: str | None,
    status: int,
    code: str,
) -> None:
    """AC-210: con su margen (OPS-R004), y sin escribir nada."""
    answered, error = _start_upload(app, admin, size)

    assert (answered, error["code"]) == (status, code)
    assert inbox(app_container) == []
