"""El worker cuando se corta, cuando lo paran y cuando la base de datos no responde."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from contextlib import closing

import pytest
from identity_support import FakeClock
from jobs_support import (
    SECRET_TITLE,
    TRANSIENT,
    FakeHandler,
    FakeStop,
    NewRunner,
    UploadOne,
    job_of,
    log_lines,
)

from app.container import Container
from app.contexts.jobs.domain.job import JobKind
from app.contexts.jobs.ports.handlers import JobStoppedError, StopRequested
from app.platform import db as platform_db
from app.worker.main import keep_working

pytestmark = pytest.mark.usefixtures("no_initial_models")


# --- Cortes y paradas


def test_interrupted_job_goes_back_behind_the_others(
    app_container: Container,
    runner_with: NewRunner,
    upload_one: UploadOne,
    clock: FakeClock,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-204. Lo deja en curso, como un worker que se corta sin avisar."""
    first, second = upload_one("uno"), upload_one("dos")
    with app_container.jobs_transaction() as store:
        store.jobs.take_next(list(JobKind), clock())
    handler = FakeHandler()
    runner = runner_with(handler)

    assert runner.run_next() is True
    assert runner.run_next() is False

    assert handler.documents == [second["id"]]
    assert job_of(app_container, first) == {
        "state": "pending",
        "attempts": 1,
        "reason": "interrupted",
    }
    [line] = log_lines(capsys, "job_interrupted")
    assert (line["attempt"], line["will_retry"]) == (1, True)
    clock.advance(minutes=1)
    assert runner.run_next() is True
    assert job_of(app_container, first) == {"state": "done", "attempts": 2, "reason": None}


def test_job_interrupted_in_its_last_attempt_is_a_failure(
    app_container: Container,
    runner_with: NewRunner,
    upload_one: UploadOne,
    clock: FakeClock,
) -> None:
    """AC-204."""
    document = upload_one("uno")
    runner = runner_with(FakeHandler(TRANSIENT, TRANSIENT, TRANSIENT))
    for _ in range(3):
        runner.run_next()
        clock.advance(hours=1)
    with app_container.jobs_transaction() as store:
        store.jobs.take_next(list(JobKind), clock())

    assert runner.run_next() is False

    assert job_of(app_container, document) == {
        "state": "failed",
        "attempts": 4,
        "reason": "interrupted",
    }


def test_orderly_stop_gives_the_attempt_back(
    app_container: Container,
    runner_with: NewRunner,
    upload_one: UploadOne,
    clock: FakeClock,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-109: a mitad del cuarto intento, y sin tomar otro despues."""
    document, other = upload_one("uno"), upload_one("dos")
    stop = FakeStop()

    class Patient(FakeHandler):
        def run(self, document_id: str, stop_requested: StopRequested) -> None:
            super().run(document_id, stop_requested)
            if document_id == document["id"]:
                assert stop_requested() is False
                stop.set()
                assert stop_requested() is True
                raise JobStoppedError

    failing = runner_with(FakeHandler(TRANSIENT, lambda: None, TRANSIENT, TRANSIENT))
    for _ in range(4):
        failing.run_next()
        clock.advance(hours=1)
    patient = Patient()

    keep_working(runner_with(patient, stop.is_set).run_next, stop)

    assert patient.documents == [document["id"]]
    assert stop.waits == []
    assert job_of(app_container, document) == {
        "state": "pending",
        "attempts": 3,
        "reason": "unexpected_error",
    }
    assert job_of(app_container, other)["state"] == "done"
    assert len(log_lines(capsys, "job_stopped")) == 1
    assert runner_with(FakeHandler()).run_next() is True
    assert job_of(app_container, document) == {"state": "done", "attempts": 4, "reason": None}


# --- Base de datos ocupada


@pytest.fixture
def hold_database(
    app_container: Container, monkeypatch: pytest.MonkeyPatch
) -> Callable[[], sqlite3.Connection]:
    """Otro programa escribe y no termina. Lo normal seria esperarlo diez segundos."""
    monkeypatch.setattr(platform_db, "BUSY_TIMEOUT_MS", 50)
    app_container.engine.dispose()

    def hold() -> sqlite3.Connection:
        connection = sqlite3.connect(
            app_container.settings.database_path, isolation_level=None, check_same_thread=False
        )
        connection.execute("BEGIN IMMEDIATE")
        return connection

    return hold


def test_busy_database_does_not_stop_the_worker(
    app_container: Container,
    runner_with: NewRunner,
    upload_one: UploadOne,
    hold_database: Callable[[], sqlite3.Connection],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-206: al buscar trabajo."""
    document = upload_one("uno")
    stop = FakeStop(waits=2)

    with closing(hold_database()) as other:
        run_next = runner_with(FakeHandler()).run_next

        def first_busy_then_free() -> bool:
            if stop.waits and other.in_transaction:
                other.execute("ROLLBACK")
            return run_next()

        keep_working(first_busy_then_free, stop)

    assert stop.waits == [5, 5]
    assert len(log_lines(capsys, "worker_error")) == 1
    assert job_of(app_container, document)["state"] == "done"


def test_result_that_cannot_be_saved_is_recovered(
    app_container: Container,
    runner_with: NewRunner,
    upload_one: UploadOne,
    clock: FakeClock,
    hold_database: Callable[[], sqlite3.Connection],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-206: al anotar el resultado. Tampoco sale el texto del error del trabajo."""
    document = upload_one("uno")
    held: list[sqlite3.Connection] = []

    def fail_and_hold() -> None:
        held.append(hold_database())
        raise ValueError(SECRET_TITLE)

    runner = runner_with(FakeHandler(fail_and_hold))
    keep_working(runner.run_next, FakeStop())
    assert job_of(app_container, document)["state"] == "running"
    held[0].close()

    assert runner.run_next() is False

    output = capsys.readouterr().out
    assert "worker_error" in output
    assert SECRET_TITLE not in output
    assert job_of(app_container, document)["state"] == "pending"
    clock.advance(minutes=1)
    assert runner.run_next() is True
    assert job_of(app_container, document)["state"] == "done"
