"""Exportar por HTTP: pedirla, ver la ultima y descargarla (ops_contracts.md, «Endpoints HTTP»).

AC-006, AC-109, AC-110, AC-208, AC-214 y AC-301. El servidor esta en la hora de Madrid.
"""

from __future__ import annotations

import shutil
from collections.abc import Callable

import pytest
import sqlalchemy as sa
from documents_support import assert_refused
from fastapi.testclient import TestClient
from identity_support import FakeClock
from pydantic import SecretStr

from app.config import Settings
from app.container import Container
from app.contexts.identity.domain.account import Account
from app.contexts.ops.adapters.exports import LocalExportFolder
from app.contexts.ops.domain.backup import Backup, BackupOrigin

pytestmark = pytest.mark.usefixtures("no_initial_models")

needs_rclone = pytest.mark.skipif(
    shutil.which("rclone") is None, reason="Falta rclone, que trae la imagen de copias"
)

KEY = "una clave inventada para las pruebas, larga"
BACKUPS = "/api/v1/backups"
CURRENT = "/api/v1/backup-exports/current"
FILE = f"{CURRENT}/file"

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
def backup(app_container: Container, clock: FakeClock) -> Backup:
    """Hecha a las 11:00 en Madrid."""
    return app_container.take_backup.run(BackupOrigin.DAILY, clock())


@pytest.fixture
def keyless(app_container: Container) -> None:
    """Antes de crear la aplicacion: sin clave en el servidor."""
    update = {"backup_encryption_key": None}
    app_container.settings = app_container.settings.model_copy(update=update)


def audited(container: Container) -> list[tuple[str, str, str | None]]:
    query = sa.text(
        "SELECT action, target_id, actor_account_id FROM audit_log"
        " WHERE action LIKE 'backup.%' ORDER BY rowid"
    )
    with container.session_factory() as session:
        return [(row[0], row[1], row[2]) for row in session.execute(query)]


@pytest.mark.parametrize(
    ("method", "path"),
    [("post", f"{BACKUPS}/20261222T100000Z-diaria/exports"), ("get", CURRENT), ("get", FILE)],
)
@pytest.mark.parametrize("who", ["owner", "lola"])
def test_only_the_admin(request: pytest.FixtureRequest, who: str, method: str, path: str) -> None:
    """AC-301 y WKS-R005: lleva los datos de todos los talleres."""
    browser: TestClient = request.getfixturevalue(who)
    assert_refused(browser.request(method, path), 403)


@needs_rclone
def test_the_admin_exports_and_downloads(
    admin: TestClient, app_container: Container, ana: Account, backup: Backup, clock: FakeClock
) -> None:
    """AC-006: el encargo, y al hacerlo `copias`, el fichero y lo que queda anotado."""
    asked = admin.post(f"{BACKUPS}/{backup.id}/exports")

    assert asked.status_code == 202
    assert (asked.json()["kind"], asked.json()["status"]) == ("export", "pending")
    assert asked.json()["backup_id"] == backup.id
    assert_refused(admin.get(CURRENT), 404)

    clock.advance(minutes=5)
    app_container.serve_requests.run_next()

    current = admin.get(CURRENT)
    assert current.status_code == 200
    found = LocalExportFolder(app_container.settings.backup_target_path).current()
    assert found is not None
    assert current.json() == {
        "backup_id": backup.id,
        "label": "2026-12-22 11:00",
        "file_name": "open-garage-2026-12-22-1100.tar.bin",
        "bytes": found.path.stat().st_size,
        "expires_at": "2026-12-23T10:05:00Z",
    }
    downloaded = admin.get(FILE)
    assert downloaded.status_code == 200
    assert downloaded.content == found.path.read_bytes()
    assert downloaded.headers["content-type"] == "application/octet-stream"
    assert downloaded.headers["cache-control"] == "no-store"
    assert downloaded.headers["content-disposition"] == (
        'attachment; filename="open-garage-2026-12-22-1100.tar.bin"'
    )
    assert audited(app_container) == [
        ("backup.exported", backup.id, ana.id),
        ("backup.downloaded", backup.id, ana.id),
    ]


@needs_rclone
def test_an_export_is_gone_after_a_day(
    admin: TestClient, app_container: Container, backup: Backup, clock: FakeClock
) -> None:
    """AC-110: la API deja de darla a las 24 horas, aunque `copias` aun no la haya borrado."""
    admin.post(f"{BACKUPS}/{backup.id}/exports")
    app_container.serve_requests.run_next()
    clock.advance(hours=24)

    assert_refused(admin.get(CURRENT), 404)
    assert_refused(admin.get(FILE), 404)


def test_an_export_waits_its_turn(
    admin: TestClient, app_container: Container, backup: Backup
) -> None:
    """AC-109: lo que se pide despues espera a que termine, en orden."""
    export = admin.post(f"{BACKUPS}/{backup.id}/exports").json()
    later = admin.post(BACKUPS).json()

    assert [each["id"] for each in admin.get("/api/v1/backup-status").json()["requests"]] == [
        export["id"],
        later["id"],
    ]
    first = app_container.serve_requests.run_next()
    assert first is not None
    assert first.id == export["id"]


@pytest.mark.usefixtures("keyless")
def test_an_export_without_a_key_is_refused(
    admin: TestClient, app_container: Container, backup: Backup
) -> None:
    """AC-208: nada se apunta."""
    response = admin.post(f"{BACKUPS}/{backup.id}/exports")

    assert_refused(response, 409)
    assert response.json()["error"]["message"] == "Falta la clave de cifrado en el servidor"
    assert app_container.ops_state.open_requests() == []


def test_a_backup_that_is_gone_cannot_be_exported(
    admin: TestClient, app_container: Container
) -> None:
    """AC-214."""
    response = admin.post(f"{BACKUPS}/20261201T020000Z-diaria/exports")

    assert_refused(response, 404)
    assert response.json()["error"]["message"] == "Esa copia ya no está"
    assert app_container.ops_state.open_requests() == []
