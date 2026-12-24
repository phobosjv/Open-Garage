"""El OCR, por tandas y pagina a pagina. Los programas son simulados."""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlalchemy as sa
from documents_support import Json, Saved, a_photo, upload, uploaded, url
from fastapi.testclient import TestClient
from identity_support import FakeClock
from ingestion_support import (
    NATIVE,
    SCANNED,
    Programs,
    a_worker,
    fails,
    nothing,
    pages,
    preparation,
    work,
)
from jobs_support import log_lines

from app.config import Settings
from app.container import Container
from app.contexts.documents.domain.preparation import Obstacle, PreparationFailedError
from app.platform.logging import configure_logging
from app.shared.errors import StorageFullError
from app.shared.programs import ProgramFailedError, ProgramFailure, ProgramStoppedError

OCR_JOB = sa.text(
    "SELECT state, attempts, reason FROM job WHERE document_id = :id AND kind = 'document.ocr'"
)


@pytest.fixture
def settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"ocr_enabled": True})


@pytest.fixture
def programs(app_container: Container) -> Programs:
    return Programs(app_container)


@pytest.fixture
def scanned(
    app_container: Container,
    owner: TestClient,
    category: str,
    clock: FakeClock,
    programs: Programs,
) -> Json:
    """Un manual de cuatro paginas escaneadas, que ya ha pasado por el primer trabajo."""
    programs.pdf.texts = {b"manual": [SCANNED] * 4, b"frenos": [NATIVE]}
    document = uploaded(owner, category, "manual")
    assert a_worker(app_container, clock).run_next()
    return document


def ocr_job(container: Container, document: Json) -> tuple[object, ...]:
    with container.session_factory() as session:
        return tuple(session.execute(OCR_JOB, {"id": document["id"]}).one())


def read_so_far(container: Container, document: Json) -> list[int]:
    return [position for position, _, origin in pages(container, document) if origin == "ocr"]


# --- Por tandas


def test_quick_things_go_between_turns(
    app_container: Container,
    owner: TestClient,
    category: str,
    clock: FakeClock,
    programs: Programs,
    scanned: Json,
) -> None:
    """AC-102: a un minuto por pagina, en cada tanda caben dos."""
    programs.ocr.on_every_page = lambda: clock.advance(minutes=1)
    worker = a_worker(app_container, clock)

    assert worker.run_next()

    assert programs.ocr.read == ["página 1", "página 2"]
    assert ocr_job(app_container, scanned) == ("pending", 0, None)
    assert preparation(owner, scanned)["state"] == "pending"

    quick = uploaded(owner, category, "frenos")
    assert worker.run_next()

    assert preparation(owner, quick)["state"] == "ready"
    assert len(programs.ocr.read) == 2

    # Al acabar la ultima pagina no hace falta otra tanda para darse cuenta.
    assert work(worker) == 1
    assert read_so_far(app_container, scanned) == [1, 2, 3, 4]
    assert ocr_job(app_container, scanned)[0] == "done"
    assert preparation(owner, scanned)["state"] == "ready"


def test_each_turn_reads_a_page_however_slow_it_is(
    app_container: Container, clock: FakeClock, programs: Programs, scanned: Json
) -> None:
    programs.ocr.on_every_page = lambda: clock.advance(hours=1)

    assert work(a_worker(app_container, clock)) == 4

    assert read_so_far(app_container, scanned) == [1, 2, 3, 4]


@pytest.mark.parametrize(
    ("error", "attempts"), [(ProgramStoppedError(), 0), (KeyboardInterrupt(), 1)]
)
def test_reading_goes_on_where_it_was_left(
    app_container: Container,
    clock: FakeClock,
    programs: Programs,
    scanned: Json,
    error: BaseException,
    attempts: int,
) -> None:
    """AC-103: si se le pide parar, y si se corta sin avisar."""

    def cut() -> None:
        raise error

    programs.ocr.on_page = {"página 3": cut}
    worker = a_worker(app_container, clock)
    if isinstance(error, KeyboardInterrupt):
        with pytest.raises(KeyboardInterrupt):
            worker.run_next()
        clock.advance(minutes=1)
    else:
        worker.run_next()
    assert read_so_far(app_container, scanned) == [1, 2]
    assert ocr_job(app_container, scanned)[1] == attempts

    programs.ocr.on_page = {}
    programs.ocr.read.clear()
    worker = a_worker(app_container, clock)
    worker.run_next()
    clock.advance(minutes=1)
    work(worker)

    assert programs.ocr.read == ["página 3", "página 4"]
    assert read_so_far(app_container, scanned) == [1, 2, 3, 4]


def test_people_can_work_while_a_page_is_read(
    app_container: Container,
    owner: TestClient,
    category: str,
    clock: FakeClock,
    programs: Programs,
    scanned: Json,
) -> None:
    """PERS-R002."""
    programs.ocr.on_page = {"página 2": lambda: uploaded(owner, category, "frenos")}

    assert work(a_worker(app_container, clock)) == 2

    assert read_so_far(app_container, scanned) == [1, 2, 3, 4]


def test_each_page_uses_its_own_folder_and_leaves_nothing(
    app_container: Container, clock: FakeClock, programs: Programs, scanned: Json
) -> None:
    """Con la imagen anterior a mano, una que no se dibuja se leeria como si fuera la otra."""
    programs.ocr.on_page = {"página 2": fails(ProgramFailedError(ProgramFailure.ERROR))}

    work(a_worker(app_container, clock))

    folders: list[Path] = programs.pdf.folders
    assert len(set(folders)) == 4
    assert not any(folder.exists() for folder in folders)


# --- Paginas que no se pueden leer


@pytest.mark.parametrize("cause", list(ProgramFailure))
def test_impossible_page_does_not_stop_the_rest(
    app_container: Container,
    owner: TestClient,
    clock: FakeClock,
    programs: Programs,
    scanned: Json,
    capsys: pytest.CaptureFixture[str],
    cause: ProgramFailure,
) -> None:
    """AC-108 y AC-213: se anota cual y por que, pero no lo que escribe el programa."""
    configure_logging()
    error = ProgramFailedError(cause, 1, "no puedo con zutano.pdf")
    programs.ocr.on_page = {"página 2": fails(error)}

    assert work(a_worker(app_container, clock)) == 1

    assert programs.ocr.read == ["página 1", "página 3", "página 4"]
    assert pages(app_container, scanned)[1] == (2, "", "ocr")
    told = preparation(owner, scanned)
    assert (told["state"], told["has_text"], told["is_partial"]) == ("ready", True, True)
    output = capsys.readouterr()
    assert "zutano" not in output.out + output.err


def test_record_of_an_unread_page_says_which_job_it_was(
    app_container: Container,
    clock: FakeClock,
    programs: Programs,
    scanned: Json,
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging()
    programs.ocr.on_page = {"página 2": fails(ProgramFailedError(ProgramFailure.TIMEOUT))}

    a_worker(app_container, clock).run_next()

    unread, done = log_lines(capsys, "document_page_unread", "job_done")
    assert (unread["position"], unread["cause"]) == (2, "timeout")
    assert unread["job_id"] == done["job_id"]
    assert set(unread) == {"event", "level", "timestamp", "job_id", "position", "cause"}


# --- Lo que no es culpa de la pagina


@pytest.mark.parametrize("error", [RuntimeError(), StorageFullError()])
def test_ocr_that_is_not_ready_gives_no_page_as_read(
    app_container: Container,
    owner: TestClient,
    clock: FakeClock,
    programs: Programs,
    scanned: Json,
    error: Exception,
) -> None:
    """AC-206."""
    programs.ocr.on_start = fails(error)
    worker = a_worker(app_container, clock)

    worker.run_next()

    state, attempts, reason = ocr_job(app_container, scanned)
    assert (state, attempts) == ("pending", 1)
    assert reason in ("unexpected_error", "storage_full")
    assert read_so_far(app_container, scanned) == []
    assert preparation(owner, scanned)["state"] == "pending"

    programs.ocr.on_start = nothing
    clock.advance(minutes=1)
    work(worker)

    assert read_so_far(app_container, scanned) == [1, 2, 3, 4]
    assert preparation(owner, scanned)["is_partial"] is False


def test_missing_disk_gives_no_page_as_read(
    app_container: Container,
    clock: FakeClock,
    programs: Programs,
    scanned: Json,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Si se desconecta el disco, el documento se lee cuando vuelve."""
    monkeypatch.setattr(programs.pdf, "draw_page", lambda *_: fails(FileNotFoundError())())

    a_worker(app_container, clock).run_next()

    assert ocr_job(app_container, scanned) == ("pending", 1, "unexpected_error")
    assert read_so_far(app_container, scanned) == []


def test_damaged_photo_fails(
    app_container: Container,
    owner: TestClient,
    category: str,
    clock: FakeClock,
    programs: Programs,
) -> None:
    """AC-201: no es una pagina suelta que falte, es el documento entero."""
    programs.photos.meanwhile = fails(PreparationFailedError(Obstacle.DAMAGED))
    photo = upload(owner, category, a_photo(), "placa.jpg").json()

    work(a_worker(app_container, clock))

    told = preparation(owner, photo)
    assert (told["state"], told["reason"]) == ("failed", "damaged")
    assert pages(app_container, photo) == [(1, "", None)]


def test_document_deleted_between_pages_leaves_nothing(
    app_container: Container,
    owner: TestClient,
    clock: FakeClock,
    programs: Programs,
    scanned: Json,
    saved: Saved,
) -> None:
    """AC-113."""

    def delete() -> None:
        assert owner.patch(url(scanned), json={"is_trashed": True}).status_code == 200
        assert owner.delete(url(scanned)).status_code == 204

    programs.ocr.on_page = {"página 2": delete}

    assert work(a_worker(app_container, clock)) == 1

    assert programs.ocr.read == ["página 1", "página 2"]
    after = saved()
    assert (after["document_chunk"], after["job"]) == ([], [])
