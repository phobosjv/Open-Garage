"""El worker saca el texto que ya trae cada documento. Los programas son simulados."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from documents_support import Json, Saved, a_photo, upload, uploaded, url
from fastapi.testclient import TestClient
from identity_support import FakeClock
from ingestion_support import (
    NATIVE,
    SCANNED,
    Programs,
    a_worker,
    fails,
    pages,
    preparation,
    work,
)
from jobs_support import job_of, log_lines

from app.config import Settings
from app.container import Container
from app.contexts.documents.domain.preparation import Obstacle, PreparationFailedError
from app.contexts.jobs.domain.job import JobKind, JobPriority
from app.platform.logging import configure_logging
from app.shared.errors import StorageFullError
from app.shared.programs import ProgramStoppedError

READY = {
    "state": "ready",
    "reason": None,
    "has_text": True,
    "is_partial": False,
    "has_pdf": False,
}
PENDING = READY | {"state": "pending", "has_text": False}


@pytest.fixture
def settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"ocr_enabled": True})


@pytest.fixture
def programs(app_container: Container) -> Programs:
    return Programs(app_container)


@pytest.fixture
def finish(app_container: Container, clock: FakeClock) -> Callable[[], int]:
    return lambda: work(a_worker(app_container, clock))


def upload_text(browser: TestClient, category: str, content: bytes) -> Json:
    created = upload(browser, category, content, "notas.txt")
    assert created.status_code == 201, created.text
    document: Json = created.json()
    return document


# --- Cada formato


def test_pdf_with_text_is_ready_without_the_ocr(
    app_container: Container,
    owner: TestClient,
    category: str,
    programs: Programs,
    finish: Callable[[], int],
) -> None:
    """AC-001 y AC-009."""
    programs.pdf.texts = {b"motor": [NATIVE, f"{NATIVE} 2", f"{NATIVE} 3"]}
    document = uploaded(owner, category, "motor")
    assert document["preparation"] == PENDING

    assert finish() == 1

    assert preparation(owner, document) == READY
    [listed] = owner.get("/api/v1/documents").json()["items"]
    assert listed["preparation"] == READY
    assert pages(app_container, document) == [
        (1, NATIVE, "native"),
        (2, f"{NATIVE} 2", "native"),
        (3, f"{NATIVE} 3", "native"),
    ]
    assert programs.ocr.read == []


def test_scanned_pages_of_a_pdf_go_through_the_ocr(
    app_container: Container,
    owner: TestClient,
    category: str,
    clock: FakeClock,
    programs: Programs,
) -> None:
    """AC-003 y AC-009: sigue pendiente hasta que se leen."""
    programs.pdf.texts = {b"motor": [NATIVE, SCANNED]}
    document = uploaded(owner, category, "motor")
    worker = a_worker(app_container, clock)

    assert worker.run_next()

    assert preparation(owner, document) == PENDING | {"has_text": True}
    assert pages(app_container, document) == [(1, NATIVE, "native"), (2, "", None)]

    assert work(worker) == 1

    assert preparation(owner, document) == READY
    assert pages(app_container, document)[1] == (2, "Leído: página 2", "ocr")


@pytest.mark.parametrize("image_format", ["JPEG", "PNG", "WEBP"])
def test_photo_goes_through_the_ocr(
    app_container: Container,
    owner: TestClient,
    category: str,
    programs: Programs,
    finish: Callable[[], int],
    image_format: str,
) -> None:
    """AC-004."""
    document = upload(owner, category, a_photo(image_format), "placa.jpg").json()

    assert finish() == 2

    assert pages(app_container, document) == [(1, "Leído: foto", "ocr")]
    assert preparation(owner, document) == READY


@pytest.mark.usefixtures("programs")
@pytest.mark.parametrize("charset", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
def test_plain_text_keeps_its_letters(
    app_container: Container,
    owner: TestClient,
    category: str,
    finish: Callable[[], int],
    charset: str,
) -> None:
    """AC-005."""
    text = "Señal del cigüeñal: según la válvula\r\n" * 200
    document = upload_text(owner, category, text.encode(charset))

    assert finish() == 1

    chunks = pages(app_container, document)
    assert "".join(chunk for _, chunk, _ in chunks) == text
    assert [position for position, *_ in chunks] == [1, 2, 3]
    assert {origin for *_, origin in chunks} == {"native"}
    assert preparation(owner, document) == READY


# --- Limites


@pytest.mark.usefixtures("programs")
def test_long_plain_text_is_kept_up_to_the_limit(
    app_container: Container, owner: TestClient, category: str, finish: Callable[[], int]
) -> None:
    """AC-107. El corte cae en mitad de una letra, que se queda fuera."""
    limit = 20 * 1024**2
    document = upload_text(owner, category, b"x" + "ñ".encode() * (limit // 2))

    finish()

    chunks = pages(app_container, document)
    assert sum(len(chunk.encode()) for _, chunk, _ in chunks) == limit - 1
    assert "\ufffd" not in chunks[-1][1]
    assert preparation(owner, document) == READY | {"is_partial": True}


def test_pdf_with_too_many_pages_says_so(
    owner: TestClient, category: str, programs: Programs, finish: Callable[[], int]
) -> None:
    """AC-107."""
    programs.pdf.texts, programs.pdf.has_more = {b"motor": [NATIVE]}, True
    document = uploaded(owner, category, "motor")

    finish()

    assert preparation(owner, document) == READY | {"is_partial": True}


# --- Otra vez, o a la vez que otras cosas


def test_preparing_again_leaves_the_same(
    app_container: Container,
    owner: TestClient,
    category: str,
    clock: FakeClock,
    programs: Programs,
    finish: Callable[[], int],
) -> None:
    """AC-115."""
    programs.pdf.texts = {b"motor": [NATIVE, SCANNED]}
    document = uploaded(owner, category, "motor")
    finish()
    before = pages(app_container, document)

    with app_container.jobs_transaction() as store:
        kind, priority = JobKind.PREPARE_DOCUMENT, JobPriority.BULK
        store.jobs.enqueue(kind, str(document["id"]), priority, clock())

    assert finish() == 2
    assert pages(app_container, document) == before
    assert preparation(owner, document) == READY


def test_people_can_work_while_a_document_is_read(
    owner: TestClient, category: str, programs: Programs, finish: Callable[[], int]
) -> None:
    """PERS-R002: con una transaccion abierta, nadie podria subir nada."""
    programs.pdf.texts = {b"motor": [NATIVE], b"frenos": [NATIVE]}
    steps = iter([lambda: others.append(uploaded(owner, category, "frenos"))])
    programs.pdf.meanwhile = lambda: next(steps, lambda: None)()
    others: list[Json] = []
    document = uploaded(owner, category, "motor")

    assert finish() == 2

    assert [preparation(owner, each) for each in (document, *others)] == [READY, READY]


@pytest.mark.parametrize(
    "error", [None, FileNotFoundError(), PreparationFailedError(Obstacle.DAMAGED)]
)
def test_document_deleted_while_it_is_read_leaves_nothing(
    owner: TestClient,
    category: str,
    programs: Programs,
    finish: Callable[[], int],
    saved: Saved,
    capsys: pytest.CaptureFixture[str],
    error: Exception | None,
) -> None:
    """AC-113. Con el fichero borrado a mitad de la lectura, el programa puede dar un error."""
    configure_logging()
    programs.pdf.texts = {b"motor": [NATIVE, SCANNED]}
    document = uploaded(owner, category, "motor")

    def delete() -> None:
        assert owner.patch(url(document), json={"is_trashed": True}).status_code == 200
        assert owner.delete(url(document)).status_code == 204
        if error is not None:
            raise error

    programs.pdf.meanwhile = delete

    assert finish() == 1

    after = saved()
    assert (after["document_chunk"], after["document_preparation"], after["job"]) == ([], [], [])
    [ended] = log_lines(capsys, "job_done", "job_failed")
    assert ended["event"] == "job_done"


@pytest.mark.usefixtures("programs")
@pytest.mark.parametrize("kind", list(JobKind))
def test_document_deleted_just_before_is_not_a_failure(
    app_container: Container, saved: Saved, kind: JobKind
) -> None:
    """AC-113: despues de tomar el trabajo y antes de abrir nada."""
    before = saved()

    app_container.job_handlers[kind].run("ya-no-existe", lambda: False)

    assert saved() == before


# --- Cuando no se puede


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (PreparationFailedError(Obstacle.DAMAGED), ("failed", 1, "damaged")),
        (PreparationFailedError(Obstacle.PROTECTED), ("failed", 1, "protected")),
        (PreparationFailedError(Obstacle.TOO_COMPLEX), ("failed", 1, "too_complex")),
        (
            PreparationFailedError(Obstacle.TOO_COMPLEX, can_retry=True),
            ("pending", 1, "too_complex"),
        ),
        (StorageFullError(), ("pending", 1, "storage_full")),
        (FileNotFoundError(), ("pending", 1, "unexpected_error")),
        (ProgramStoppedError(), ("pending", 0, None)),
    ],
)
def test_failure_says_why_and_if_it_is_worth_trying_again(
    app_container: Container,
    owner: TestClient,
    category: str,
    clock: FakeClock,
    programs: Programs,
    error: Exception,
    expected: tuple[str, int, str | None],
) -> None:
    """AC-201 a AC-205 y AC-207."""
    programs.pdf.meanwhile = fails(error)
    document = uploaded(owner, category, "motor")

    a_worker(app_container, clock).run_next()

    job = job_of(app_container, document)
    assert (job["state"], job["attempts"], job["reason"]) == expected
    assert pages(app_container, document) == []
    told = preparation(owner, document)
    assert (told["state"], told["reason"]) == (expected[0], expected[2])


def test_failed_document_is_prepared_after_asking_again(
    app_container: Container,
    owner: TestClient,
    category: str,
    programs: Programs,
    finish: Callable[[], int],
) -> None:
    """AC-010, de principio a fin."""
    programs.pdf.texts = {b"motor": [NATIVE]}
    programs.pdf.meanwhile = fails(PreparationFailedError(Obstacle.DAMAGED))
    document = uploaded(owner, category, "motor")
    finish()
    programs.pdf.meanwhile = lambda: None
    assert finish() == 0

    assert owner.post(url(document, "/retries")).status_code == 200

    assert finish() == 1
    assert preparation(owner, document) == READY


def test_records_tell_nothing_about_the_document(
    owner: TestClient,
    category: str,
    programs: Programs,
    finish: Callable[[], int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-213."""
    configure_logging()
    programs.pdf.texts = {b"motor": ["Factura de Zutano, matrícula inventada", SCANNED]}
    uploaded(owner, category, "motor", title="Factura de Zutano")
    upload(owner, category, a_photo(), "zutano.jpg", title="Factura de Zutano")
    # No es de los que conoce el lector simulado: da un error que nadie esperaba.
    uploaded(owner, category, "zutano", title="Factura de Zutano")

    finish()

    written = capsys.readouterr().out.lower()
    assert "job_done" in written
    assert "job_failed" in written
    for secret in ("zutano", "factura", "matrícula", "leído", ".pdf", ".jpg", "storage"):
        assert secret not in written


# --- Sin OCR


def test_without_ocr_the_rest_works_and_scanned_pages_wait(
    app_container: Container,
    owner: TestClient,
    category: str,
    clock: FakeClock,
    programs: Programs,
) -> None:
    """AC-302 y AC-301."""
    programs.pdf.texts = {b"motor": [NATIVE], b"frenos": [SCANNED]}
    disabled = Container(app_container.settings.model_copy(update={"ocr_enabled": False}), clock)
    disabled.file_readers = app_container.file_readers
    native, scanned = (uploaded(owner, category, name) for name in ("motor", "frenos"))

    assert work(a_worker(disabled, clock)) == 2

    ids = [str(native["id"]), str(scanned["id"])]
    with disabled.documents_reading() as store:
        progress = store.queue.progress(ids)
    disabled.engine.dispose()
    assert {progress[each].state for each in ids} == {"ready"}
    assert pages(app_container, scanned) == [(1, "", None)]
    assert preparation(owner, native) == READY

    # Al activarlo, se lee sin subirlo otra vez.
    assert preparation(owner, scanned) == PENDING
    assert work(a_worker(app_container, clock)) == 1
    assert preparation(owner, scanned) == READY
