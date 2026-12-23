"""Ayudas para probar el worker sin esperar de verdad."""

from __future__ import annotations

import json
import threading
from collections.abc import Callable, Mapping

import pytest
import sqlalchemy as sa
from documents_support import Json

from app.container import Container
from app.contexts.jobs.domain.job import FailureReason
from app.contexts.jobs.ports.handlers import JobFailedError, StopRequested
from app.worker.runner import JobRunner

SECRET_TITLE = "Factura de Zutano"
TRANSIENT = JobFailedError(FailureReason.UNEXPECTED_ERROR, can_retry=True)
HOPELESS = JobFailedError(FailureReason.UNEXPECTED_ERROR, can_retry=False)

NewRunner = Callable[..., JobRunner]
UploadOne = Callable[[str], Json]


class FakeHandler:
    """Lanza cada error o hace cada cosa, por orden. Cuando se acaban, todo le sale bien."""

    def __init__(self, *steps: Exception | Callable[[], object]) -> None:
        self.steps = list(steps)
        self.documents: list[str] = []

    def run(self, document_id: str, stop_requested: StopRequested) -> None:
        self.documents.append(document_id)
        if not self.steps:
            return
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        step()


class FakeStop(threading.Event):
    """No espera de verdad: apunta cuanto, y pide parar tras unas cuantas esperas."""

    def __init__(self, waits: int = 1) -> None:
        super().__init__()
        self.left = waits
        self.waits: list[float | None] = []

    def wait(self, timeout: float | None = None) -> bool:
        self.waits.append(timeout)
        self.left -= 1
        if self.left == 0:
            self.set()
        return self.is_set()


def job_of(container: Container, document: Json) -> Mapping[str, object]:
    query = sa.text("SELECT state, attempts, reason FROM job WHERE document_id = :id")
    with container.session_factory() as session:
        return dict(session.execute(query, {"id": document["id"]}).mappings().one())


def log_lines(capsys: pytest.CaptureFixture[str], *events: str) -> list[dict[str, object]]:
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    return [line for line in lines if line["event"] in events]
