"""El worker, con un procesador de prueba y el reloj simulado."""

from __future__ import annotations

import json

import pytest
from documents_support import Json, Saved, uploaded, url
from fastapi.testclient import TestClient
from identity_support import FakeClock
from jobs_support import (
    HOPELESS,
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
from app.contexts.jobs.domain.job import FailureReason, JobKind
from app.contexts.jobs.ports.handlers import JobFailedError, JobStoppedError
from app.worker.main import keep_working
from app.worker.runner import JobRunner

pytestmark = pytest.mark.usefixtures("no_initial_models")


# --- Cuando sale bien


def test_job_is_done_without_an_open_transaction(
    app_container: Container,
    runner_with: NewRunner,
    upload_one: UploadOne,
) -> None:
    """AC-002. Con una transaccion abierta, subir otro mientras tanto se quedaria esperando."""
    document = upload_one("uno")
    meanwhile: list[Json] = []
    handler = FakeHandler(lambda: meanwhile.append(upload_one("dos")))

    assert runner_with(handler).run_next() is True

    assert handler.documents == [document["id"]]
    assert job_of(app_container, document) == {"state": "done", "attempts": 1, "reason": None}
    assert job_of(app_container, meanwhile[0])["state"] == "pending"


def test_jobs_are_done_one_after_another(runner_with: NewRunner, upload_one: UploadOne) -> None:
    """AC-003 y AC-108: solo espera cuando ya no queda ninguno."""
    documents = [upload_one(name) for name in ("uno", "dos", "tres")]
    handler, stop = FakeHandler(), FakeStop()

    keep_working(runner_with(handler).run_next, stop)

    assert handler.documents == [document["id"] for document in documents]
    assert stop.waits == [5]


def test_empty_queue_is_checked_every_five_seconds(
    runner_with: NewRunner,
) -> None:
    """AC-108."""
    stop = FakeStop(waits=3)

    keep_working(runner_with(FakeHandler()).run_next, stop)

    assert stop.waits == [5, 5, 5]


def test_without_handlers_documents_keep_waiting(
    runner_with: NewRunner,
    upload_one: UploadOne,
    saved: Saved,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-107."""
    upload_one("uno")
    before = saved()

    keep_working(runner_with(None).run_next, FakeStop(waits=2))

    assert saved() == before
    assert log_lines(capsys, "worker_error", "job_started") == []


# --- Cuando falla


def test_transient_failure_is_retried_until_it_goes_well(
    app_container: Container,
    runner_with: NewRunner,
    upload_one: UploadOne,
    clock: FakeClock,
) -> None:
    """AC-201."""
    document = upload_one("uno")
    handler = FakeHandler(TRANSIENT, TRANSIENT, TRANSIENT)
    runner = runner_with(handler)

    for attempt, minutes in enumerate((1, 5, 25), start=1):
        assert runner.run_next() is True
        assert job_of(app_container, document) == {
            "state": "pending",
            "attempts": attempt,
            "reason": "unexpected_error",
        }
        clock.advance(minutes=minutes, seconds=-1)
        assert runner.run_next() is False
        clock.advance(seconds=1)

    assert runner.run_next() is True
    assert job_of(app_container, document) == {"state": "done", "attempts": 4, "reason": None}


def test_fourth_failure_is_the_last(
    app_container: Container,
    runner_with: NewRunner,
    upload_one: UploadOne,
    clock: FakeClock,
) -> None:
    """AC-202: el motivo es el del ultimo intento."""
    document = upload_one("uno")
    last = JobFailedError(FailureReason.INTERRUPTED, can_retry=True)
    handler = FakeHandler(TRANSIENT, TRANSIENT, TRANSIENT, last)
    runner = runner_with(handler)

    for _ in range(4):
        assert runner.run_next() is True
        clock.advance(hours=1)

    assert runner.run_next() is False
    assert job_of(app_container, document) == {
        "state": "failed",
        "attempts": 4,
        "reason": "interrupted",
    }


def test_hopeless_failure_is_not_repeated(
    app_container: Container,
    runner_with: NewRunner,
    upload_one: UploadOne,
    clock: FakeClock,
) -> None:
    """AC-203."""
    document = upload_one("uno")
    runner = runner_with(FakeHandler(HOPELESS))

    assert runner.run_next() is True
    clock.advance(hours=1)

    assert runner.run_next() is False
    assert job_of(app_container, document)["state"] == "failed"
    assert job_of(app_container, document)["attempts"] == 1


def test_unexpected_error_does_not_stop_the_worker_nor_reveal_its_text(
    app_container: Container,
    runner_with: NewRunner,
    upload_one: UploadOne,
    saved: Saved,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-205."""
    first, second = upload_one("uno"), upload_one("dos")
    error = ValueError(f"no se puede leer {SECRET_TITLE}")
    error.__cause__ = KeyError(SECRET_TITLE)
    handler = FakeHandler(error)

    keep_working(runner_with(handler).run_next, FakeStop())

    assert handler.documents == [first["id"], second["id"]]
    assert job_of(app_container, first) == {
        "state": "pending",
        "attempts": 1,
        "reason": "unexpected_error",
    }
    assert job_of(app_container, second)["state"] == "done"
    output = capsys.readouterr().out
    [failure] = [json.loads(line) for line in output.splitlines() if "job_failed" in line]
    assert (failure["error"], failure["will_retry"], failure["level"]) == (
        "ValueError",
        True,
        "warning",
    )
    assert "jobs_support.py" in failure["where"][-1]
    assert SECRET_TITLE not in output
    assert SECRET_TITLE not in str(saved()["job"])


def test_deleted_document_does_not_disturb_the_worker(
    owner: TestClient,
    app_container: Container,
    runner_with: NewRunner,
    upload_one: UploadOne,
) -> None:
    """AC-105."""
    first, second = upload_one("uno"), upload_one("dos")

    def delete() -> None:
        assert owner.patch(url(first), json={"is_trashed": True}).status_code == 200
        assert owner.delete(url(first)).status_code == 204

    stop = FakeStop()
    keep_working(runner_with(FakeHandler(delete)).run_next, stop)

    assert stop.waits == [5]
    assert job_of(app_container, second)["state"] == "done"


# --- Registro


def _fail_stop_cut_and_finish(runner: JobRunner, container: Container, clock: FakeClock) -> None:
    runner.run_next()
    clock.advance(minutes=1)
    runner.run_next()
    with container.jobs_transaction() as store:
        store.jobs.take_next(list(JobKind), clock())
    runner.run_next()
    clock.advance(minutes=5)
    runner.run_next()


def test_log_says_what_happens_without_naming_the_document(
    app_container: Container,
    owner: TestClient,
    category: str,
    runner_with: NewRunner,
    clock: FakeClock,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-212."""
    uploaded(owner, category, title=SECRET_TITLE)
    runner = runner_with(FakeHandler(TRANSIENT, JobStoppedError()))
    capsys.readouterr()

    _fail_stop_cut_and_finish(runner, app_container, clock)

    output = capsys.readouterr().out
    lines = [json.loads(line) for line in output.splitlines()]
    assert [(line["event"], line["attempt"]) for line in lines] == [
        ("job_started", 1),
        ("job_failed", 1),
        ("job_started", 2),
        ("job_stopped", 2),
        ("job_interrupted", 2),
        ("job_started", 3),
        ("job_done", 3),
    ]
    assert {line["kind"] for line in lines} == {"document.prepare"}
    assert len({line["job_id"] for line in lines}) == 1
    assert [line["reason"] for line in lines if "reason" in line] == [
        "unexpected_error",
        "interrupted",
    ]
    assert all("duration_ms" in lines[index] for index in (1, 3, 6))
    assert SECRET_TITLE not in output
    assert "frenos" not in output
