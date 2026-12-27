"""Pedir que se restaure una copia: la contrasena, la fecha y de uno en uno.

AC-203, AC-204, AC-214, AC-301, AC-305 y ops_contracts.md, «POST /api/v1/backups/{id}/restorations».
La restauracion la hace `copias`, en otra pieza. El servidor esta en la hora de Madrid.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest
from documents_support import Json, assert_refused
from fastapi.testclient import TestClient
from identity_support import PASSWORD, WRONG_PASSWORD, FakeClock
from structlog.testing import capture_logs

from app.config import Settings
from app.container import Container
from app.contexts.identity.domain.account import Account
from app.contexts.ops.domain.backup import Backup, BackupOrigin

pytestmark = pytest.mark.usefixtures("no_initial_models")

BACKUPS = "/api/v1/backups"
STATUS = "/api/v1/backup-status"
LABEL = "2026-12-22 11:00"

SignIn = Callable[..., TestClient]


@pytest.fixture
def settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"tz": "Europe/Madrid"})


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
    """La diaria de hoy: las 10:00 en UTC, las 11:00 en Madrid."""
    return app_container.take_backup.run(BackupOrigin.DAILY, clock())


def restore(browser: TestClient, backup_id: str, **body: str) -> Json:
    """Devuelve la respuesta entera: codigo y cuerpo."""
    answer = {"password": PASSWORD, "confirmation": LABEL} | body
    response = browser.post(f"{BACKUPS}/{backup_id}/restorations", json=answer)
    return {"status": response.status_code, "body": response.json(), "text": response.text}


def open_requests(admin: TestClient) -> list[Json]:
    requests: list[Json] = admin.get(STATUS).json()["requests"]
    return requests


def test_the_admin_asks_to_restore_a_backup(admin: TestClient, backup: Backup) -> None:
    """Queda pendiente, para `copias`. Los espacios de los extremos de la fecha no cuentan."""
    asked = restore(admin, backup.id, confirmation=f"  {LABEL} ")

    assert asked["status"] == 202
    request = asked["body"]
    assert request == {
        "id": request["id"],
        "kind": "restore",
        "status": "pending",
        "reason": None,
        "backup_id": backup.id,
        "requested_at": "2026-12-22T10:00:00Z",
        "finished_at": None,
    }
    assert admin.get(f"/api/v1/backup-requests/{request['id']}").json() == request
    assert open_requests(admin) == [request]


@pytest.mark.parametrize("typed", ["2026-12-22 10:00", "22/12/2026 11:00", "2026-12-22", ""])
def test_a_date_that_is_not_the_one_of_the_backup(
    admin: TestClient, backup: Backup, typed: str
) -> None:
    """AC-203: la de la lista, en la hora del servidor. No gasta un intento de contrasena."""
    for _ in range(6):
        refused = restore(admin, backup.id, confirmation=typed)
        assert refused["status"] == 422
        assert refused["body"]["error"]["details"] == {"fields": ["body.confirmation"]}

    assert open_requests(admin) == []
    assert restore(admin, backup.id)["status"] == 202


def test_a_wrong_password_leaves_nothing_nor_shows_up_anywhere(
    admin: TestClient, app_container: Container, backup: Backup
) -> None:
    """AC-203 y AC-305: ni en la respuesta, ni en los registros, ni en estado.db."""
    with capture_logs() as logs:
        refused = restore(admin, backup.id, password=WRONG_PASSWORD)

    assert refused["status"] == 422
    error = refused["body"]["error"]
    assert (error["code"], error["details"]) == ("validation_error", {"fields": ["body.password"]})
    assert open_requests(admin) == []
    assert "login_failed" in [entry["event"] for entry in logs]
    state = (app_container.settings.backup_target_path / "estado.db").read_bytes()
    for seen in (refused["text"], repr(logs), state.decode("latin-1")):
        assert WRONG_PASSWORD not in seen


def test_too_many_wrong_passwords_wait_as_when_logging_in(
    admin: TestClient, new_browser: Callable[[], TestClient], ana: Account, backup: Backup
) -> None:
    """AC-203 y SEC-R004: la misma espera que al entrar, tambien para entrar."""
    for _ in range(5):
        assert restore(admin, backup.id, password=WRONG_PASSWORD)["status"] == 422

    waiting = admin.post(
        f"{BACKUPS}/{backup.id}/restorations", json={"password": PASSWORD, "confirmation": LABEL}
    )

    assert (waiting.status_code, waiting.json()["error"]["code"]) == (429, "too_many_attempts")
    assert waiting.headers["Retry-After"] == "60"
    credentials = {"username": ana.username, "password": PASSWORD}
    assert new_browser().post("/api/v1/sessions", json=credentials).status_code == 429
    assert open_requests(admin) == []


@pytest.mark.parametrize("running", [False, True])
def test_not_while_another_request_is_waiting_or_running(
    admin: TestClient, app_container: Container, clock: FakeClock, backup: Backup, running: bool
) -> None:
    """AC-204: dice que se espere. Lo que estaba no cambia."""
    other = admin.post(BACKUPS).json()
    if running:
        app_container.ops_state.take_next(clock())

    refused = restore(admin, backup.id)

    assert refused["status"] == 409
    assert refused["body"]["error"]["code"] == "conflict"
    assert [request["id"] for request in open_requests(admin)] == [other["id"]]


def test_a_backup_that_is_no_longer_there(
    admin: TestClient, app_container: Container, backup: Backup
) -> None:
    """AC-214: la rotacion la ha borrado. Tampoco una que nunca existio."""
    app_container.backup_store.remove(backup.id)

    for backup_id in (backup.id, "20261222T100000Z-manual"):
        refused = restore(admin, backup_id)
        assert refused["status"] == 404
        assert refused["body"]["error"]["message"] == "Esa copia ya no está"


@pytest.mark.parametrize("who", ["owner", "lola"])
def test_only_the_admin(request: pytest.FixtureRequest, backup: Backup, who: str) -> None:
    """AC-301 y WKS-R005: ni el responsable de un taller ni una cuenta normal."""
    browser: TestClient = request.getfixturevalue(who)
    answer = {"password": PASSWORD, "confirmation": LABEL}

    assert_refused(browser.post(f"{BACKUPS}/{backup.id}/restorations", json=answer), 403)


def test_a_backup_disk_that_is_not_there(admin: TestClient, app_container: Container) -> None:
    """AC-202: no hay copias que restaurar."""
    app_container.settings.backup_target_path.write_text("no es una carpeta")

    refused = restore(admin, "20261222T100000Z-diaria")

    assert refused["status"] == 503
    assert refused["body"]["error"]["details"] == {"reason": "target_unavailable"}
