"""El mantenimiento mientras se restaura una copia: la API y el worker se apartan.

AC-306 y ops_contracts.md, «Mantenimiento». Lo pone y lo quita `copias`, en otra pieza.
"""

from __future__ import annotations

import errno
from collections.abc import Callable
from pathlib import Path

import pytest
from documents_support import Json
from fastapi.testclient import TestClient
from identity_support import PASSWORD
from jobs_support import FakeHandler, FakeStop, NewRunner, UploadOne, job_of

from app.container import Container
from app.contexts.identity.domain.account import Account
from app.contexts.jobs.ports.handlers import JobStoppedError, StopRequested
from app.contexts.ops.adapters.maintenance_flag import MaintenanceFlag
from app.worker.main import keep_working, stop_or_restoring, unless_restoring

pytestmark = pytest.mark.usefixtures("no_initial_models")

RESTORING = {
    "code": "service_unavailable",
    "message": "Se está restaurando una copia. Vuelve a intentarlo en unos minutos",
    "details": {"reason": "restoring"},
}


@pytest.fixture
def admin(signed_in: Callable[..., TestClient], ana: Account) -> TestClient:
    return signed_in(ana.username)


# --- El fichero


def test_it_is_on_only_while_the_file_is_there(tmp_path: Path) -> None:
    maintenance = MaintenanceFlag(tmp_path)
    assert not maintenance.is_on()

    maintenance.turn_on()
    maintenance.turn_on()
    assert maintenance.is_on()
    assert (tmp_path / "mantenimiento").is_file()

    maintenance.turn_off()
    maintenance.turn_off()
    assert not maintenance.is_on()


def test_without_the_backup_disk_there_is_no_maintenance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sin el disco no se puede estar restaurando, y la API no debe pararse por el."""
    not_a_folder = tmp_path / "copias"
    not_a_folder.write_text("no es una carpeta")
    assert not MaintenanceFlag(not_a_folder).is_on()

    def failing_disk(_path: Path) -> bool:
        raise OSError(errno.EIO, "Error de entrada y salida")

    monkeypatch.setattr(Path, "is_file", failing_disk)
    assert not MaintenanceFlag(tmp_path).is_on()


# --- La API


def test_the_api_answers_that_a_backup_is_being_restored(
    admin: TestClient, new_browser: Callable[[], TestClient], app_container: Container, ana: Account
) -> None:
    """AC-306: a cualquiera, haya entrado o no, y tambien al intentar entrar."""
    app_container.maintenance.turn_on()
    credentials = {"username": ana.username, "password": PASSWORD}

    for response in (
        admin.get("/api/v1/backup-status"),
        admin.post("/api/v1/backups"),
        new_browser().get("/api/v1/sessions/current"),
        new_browser().post("/api/v1/sessions", json=credentials),
    ):
        assert response.status_code == 503
        assert response.json() == {"error": RESTORING}
        assert response.headers["X-Request-ID"]

    app_container.maintenance.turn_off()
    assert admin.get("/api/v1/backup-status").status_code == 200


def test_the_health_keeps_answering(
    new_browser: Callable[[], TestClient], app_container: Container
) -> None:
    """Docker no debe dar la API por averiada mientras se restaura."""
    app_container.maintenance.turn_on()
    browser = new_browser()

    assert browser.get("/health").json() == {"status": "ok"}
    ready = browser.get("/health/ready")
    assert (ready.status_code, ready.json()["status"]) == (200, "ok")


# --- El worker


def test_the_worker_takes_no_job_while_restoring(
    app_container: Container, runner_with: NewRunner, upload_one: UploadOne
) -> None:
    """AC-306 y ARCH-R004: lo mira antes de cada trabajo."""
    document = upload_one("uno")
    handler = FakeHandler()
    run_next = unless_restoring(runner_with(handler).run_next, app_container.maintenance.is_on)
    app_container.maintenance.turn_on()

    keep_working(run_next, FakeStop(waits=2))

    assert handler.documents == []
    assert job_of(app_container, document)["state"] == "pending"

    app_container.maintenance.turn_off()
    keep_working(run_next, FakeStop())
    assert handler.documents == [document["id"]]


class StopsWhenAsked:
    """Hace una parte, y para si se lo piden, como el OCR entre pagina y pagina."""

    def __init__(self, meanwhile: Callable[[], object]) -> None:
        self.meanwhile = meanwhile

    def run(self, document_id: str, stop_requested: StopRequested) -> None:
        self.meanwhile()
        if stop_requested():
            raise JobStoppedError


def test_the_job_in_progress_goes_back_to_the_queue(
    app_container: Container, runner_with: NewRunner, upload_one: UploadOne
) -> None:
    """Empezar a restaurar es una orden de parar: el intento no cuenta (JOB-R005)."""
    document: Json = upload_one("uno")
    handler = StopsWhenAsked(app_container.maintenance.turn_on)
    stop = stop_or_restoring(FakeStop(), app_container.maintenance.is_on)

    assert runner_with(handler, stop).run_next() is True

    assert job_of(app_container, document) == {"state": "pending", "attempts": 0, "reason": None}
