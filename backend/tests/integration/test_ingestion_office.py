"""Word y Excel: su version en PDF, verla y que desaparezca con el documento. Con LibreOffice
simulado. El de verdad, en `test_ingestion_libreoffice.py`."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from documents_support import (
    Json,
    Saved,
    a_pdf,
    an_office_file,
    assert_refused,
    on_disk,
    upload,
    uploaded,
    url,
)
from fastapi.testclient import TestClient
from identity_support import FakeClock
from ingestion_support import NATIVE, SCANNED, Programs, a_worker, fails, pages, preparation, work
from jobs_support import job_of
from sqlalchemy.orm import Session

from app.config import Settings
from app.container import Container
from app.contexts.documents.domain.preparation import Obstacle, PreparationFailedError
from app.contexts.identity.domain.account import Account
from app.contexts.jobs.domain.job import JobKind, JobPriority
from app.platform.filestore import FileStore

WORD, EXCEL = (
    an_office_file(main) for main in ("wordprocessingml.document", "spreadsheetml.sheet")
)
GIB = 1024**3


@pytest.fixture
def settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"ocr_enabled": True})


@pytest.fixture
def programs(app_container: Container) -> Programs:
    programs = Programs(app_container)
    programs.pdf.texts = {b"convertido": [NATIVE]}
    return programs


@pytest.fixture
def finish(app_container: Container, clock: FakeClock) -> Callable[[], int]:
    return lambda: work(a_worker(app_container, clock))


@pytest.fixture
def word(owner: TestClient, category: str, programs: Programs, finish: Callable[[], int]) -> Json:
    """Un Word ya preparado."""
    document = upload_word(owner, category)
    assert finish() == 1
    return document


def upload_word(browser: TestClient, category: str, **data: object) -> Json:
    created = upload(browser, category, WORD, "guia.docx", **data)
    assert created.status_code == 201, created.text
    document: Json = created.json()
    return document


def pdfs(settings: Settings) -> list[Path]:
    return [path for path in on_disk(settings) if "derived" in path.parts]


def trash(browser: TestClient, document: Json, *, is_trashed: bool = True) -> None:
    changed = browser.patch(url(document), json={"is_trashed": is_trashed})
    assert changed.status_code == 200, changed.text


# --- Convertir


@pytest.mark.parametrize(("content", "name"), [(WORD, "guia.docx"), (EXCEL, "pares.xlsx")])
def test_office_document_gets_a_pdf_and_its_text(
    app_container: Container,
    owner: TestClient,
    category: str,
    programs: Programs,
    finish: Callable[[], int],
    content: bytes,
    name: str,
) -> None:
    """AC-006 y AC-009."""
    document = upload(owner, category, content, name).json()
    assert preparation(owner, document)["has_pdf"] is False

    assert finish() == 1

    assert pages(app_container, document) == [(1, NATIVE, "native")]
    assert preparation(owner, document) == {
        "state": "ready",
        "reason": None,
        "has_text": True,
        "is_partial": False,
        "has_pdf": True,
    }
    assert programs.office.sources == [content]
    assert owner.get(url(document, "/file")).content == content


def test_scanned_page_inside_a_word_is_read_from_its_pdf(
    app_container: Container,
    owner: TestClient,
    category: str,
    programs: Programs,
    finish: Callable[[], int],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Un Word puede llevar fotos de paginas."""
    programs.pdf.texts = {b"convertido": [NATIVE, SCANNED]}
    drawn: list[bytes] = []
    draw = programs.pdf.draw_page

    def spy(pdf: Path, *rest: object) -> None:
        drawn.append(pdf.read_bytes())
        draw(pdf, *rest)  # type: ignore[arg-type]

    monkeypatch.setattr(programs.pdf, "draw_page", spy)
    document = upload_word(owner, category)

    assert finish() == 2

    assert drawn == [programs.office.converted]
    assert pages(app_container, document)[1] == (2, "Leído: página 2", "ocr")


def test_converting_again_replaces_the_pdf(
    app_container: Container,
    owner: TestClient,
    clock: FakeClock,
    programs: Programs,
    finish: Callable[[], int],
    word: Json,
) -> None:
    """AC-115."""
    before = pages(app_container, word)
    programs.office.converted = a_pdf("convertido otra vez")
    with app_container.jobs_transaction() as store:
        kind, priority = JobKind.PREPARE_DOCUMENT, JobPriority.BULK
        store.jobs.enqueue(kind, str(word["id"]), priority, clock())

    assert finish() == 1

    assert owner.get(url(word, "/pdf")).content == programs.office.converted
    assert len(pdfs(app_container.settings)) == 1
    assert pages(app_container, word) == before


def test_people_can_work_while_a_word_is_converted(
    owner: TestClient, category: str, programs: Programs, finish: Callable[[], int]
) -> None:
    """PERS-R002."""
    programs.pdf.texts |= {b"frenos": [NATIVE]}
    others: list[Json] = []
    programs.office.meanwhile = lambda: others.append(uploaded(owner, category, "frenos"))
    upload_word(owner, category)

    assert finish() == 2

    assert preparation(owner, others[0])["state"] == "ready"


@pytest.mark.parametrize("obstacle", [Obstacle.DAMAGED, Obstacle.TOO_COMPLEX])
def test_word_that_cannot_be_converted_leaves_nothing(
    app_container: Container,
    owner: TestClient,
    category: str,
    programs: Programs,
    finish: Callable[[], int],
    obstacle: Obstacle,
) -> None:
    """AC-203, y AC-101: el original se sigue pudiendo descargar."""
    programs.office.meanwhile = fails(PreparationFailedError(obstacle))
    document = upload_word(owner, category)

    assert finish() == 1

    told = preparation(owner, document)
    assert (told["state"], told["reason"], told["has_pdf"]) == ("failed", obstacle, False)
    assert pdfs(app_container.settings) == []
    assert owner.get(url(document, "/file")).content == WORD


def test_pdf_without_its_text_is_not_kept(
    app_container: Container,
    owner: TestClient,
    category: str,
    programs: Programs,
    finish: Callable[[], int],
) -> None:
    """Se guardan los dos o ninguno."""
    programs.pdf.meanwhile = fails(PreparationFailedError(Obstacle.TOO_COMPLEX))
    document = upload_word(owner, category)

    finish()

    assert pdfs(app_container.settings) == []
    assert preparation(owner, document)["has_pdf"] is False


def test_full_disk_leaves_nothing_half_done(
    app_container: Container,
    owner: TestClient,
    category: str,
    clock: FakeClock,
    programs: Programs,
    finish: Callable[[], int],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AC-205: justo un byte menos del sitio que hace falta."""
    document = upload_word(owner, category)
    needed = 2 * GIB + len(programs.office.converted)
    monkeypatch.setattr(FileStore, "free_bytes", lambda _: needed - 1)

    finish()

    assert job_of(app_container, document) == {
        "state": "pending",
        "attempts": 1,
        "reason": "storage_full",
    }
    assert pdfs(app_container.settings) == []
    assert pages(app_container, document) == []

    monkeypatch.setattr(FileStore, "free_bytes", lambda _: needed)
    clock.advance(minutes=1)
    assert finish() == 1
    assert preparation(owner, document)["has_pdf"] is True


# --- Verlo


def test_pdf_is_seen_in_the_browser(owner: TestClient, programs: Programs, word: Json) -> None:
    """AC-008."""
    whole = owner.get(url(word, "/pdf"))
    part = owner.get(url(word, "/pdf"), headers={"Range": "bytes=0-3"})
    original = owner.get(url(word, "/file"))

    assert (whole.status_code, whole.content) == (200, programs.office.converted)
    assert (part.status_code, part.content) == (206, programs.office.converted[:4])
    for answer in (whole, part):
        assert answer.headers["content-type"] == "application/pdf"
        assert answer.headers["content-disposition"] == "inline; filename*=utf-8''Frenos.pdf"
        for name in ("content-security-policy", "x-content-type-options", "cache-control"):
            assert answer.headers.get(name) == original.headers.get(name), name


def test_what_has_no_pdf_version_is_not_found(
    app_container: Container,
    signed_in: Callable[..., TestClient],
    ana: Account,
    owner: TestClient,
    category: str,
    programs: Programs,
    finish: Callable[[], int],
    word: Json,
) -> None:
    """AC-209: un PDF, un Word pendiente, y el que es privado de otro taller."""
    programs.pdf.texts |= {b"frenos": [NATIVE]}
    pdf = uploaded(owner, category, "frenos")
    finish()
    admin = signed_in(ana.username)
    waiting = upload_word(admin, category)

    for browser, document in ((owner, pdf), (admin, waiting)):
        refused = browser.get(url(document, "/pdf"))
        assert_refused(refused, 404)
        assert refused.json()["error"]["message"] == "Este documento no tiene versión en PDF"
    refused = admin.get(url(word, "/pdf"))
    assert_refused(refused, 404)
    assert refused.json()["error"]["message"] == "No se encontró el documento"


def test_pdf_needs_a_session(new_browser: Callable[[], TestClient], word: Json) -> None:
    assert new_browser().get(url(word, "/pdf")).status_code == 401


def test_shared_word_is_seen_by_everyone_until_it_is_withdrawn(
    signed_in: Callable[..., TestClient],
    ana: Account,
    owner: TestClient,
    programs: Programs,
    word: Json,
) -> None:
    """AC-116."""
    other = signed_in(ana.username)
    assert owner.put(url(word, "/sharing")).status_code == 204

    assert preparation(other, word)["has_pdf"] is True
    assert other.get(url(word, "/pdf")).content == programs.office.converted

    assert owner.delete(url(word, "/sharing")).status_code == 204
    for each in ("", "/pdf"):
        assert_refused(other.get(url(word, each)), 404)
    assert owner.get(url(word, "/pdf")).status_code == 200


# --- Eliminarlo


def test_pdf_lasts_until_the_document_is_deleted(
    app_container: Container, owner: TestClient, word: Json, saved: Saved
) -> None:
    """AC-112."""
    for is_trashed in (True, False, True):
        trash(owner, word, is_trashed=is_trashed)
        assert owner.get(url(word, "/pdf")).status_code == 200
        assert len(pages(app_container, word)) == 1

    assert owner.delete(url(word)).status_code == 204

    assert on_disk(app_container.settings) == []
    after = saved()
    assert (after["document_chunk"], after["document_preparation"]) == ([], [])


def test_pdf_is_still_there_if_the_document_could_not_be_deleted(
    app_container: Container, owner: TestClient, word: Json, monkeypatch: pytest.MonkeyPatch
) -> None:
    """El disco no se puede deshacer: va despues de confirmar lo demas."""

    def fail(_: Session) -> None:
        raise RuntimeError("fallo simulado")

    trash(owner, word)
    with monkeypatch.context() as patched:
        patched.setattr(Session, "commit", fail)
        assert owner.delete(url(word)).status_code == 500

    assert len(pdfs(app_container.settings)) == 1
    assert owner.get(url(word, "/pdf")).status_code == 200


@pytest.mark.parametrize("error", [None, FileNotFoundError()])
def test_word_deleted_while_it_is_converted_leaves_nothing(
    app_container: Container,
    owner: TestClient,
    category: str,
    programs: Programs,
    finish: Callable[[], int],
    saved: Saved,
    error: Exception | None,
) -> None:
    """AC-113: aunque el PDF llegue a crearse."""
    document = upload_word(owner, category)

    def delete() -> None:
        trash(owner, document)
        assert owner.delete(url(document)).status_code == 204
        if error is not None:
            raise error

    programs.office.meanwhile = delete

    assert finish() == 1

    assert on_disk(app_container.settings) == []
    after = saved()
    assert (after["document_chunk"], after["document_preparation"], after["job"]) == ([], [], [])


def test_each_workshop_has_its_own_pdf(
    app_container: Container,
    signed_in: Callable[..., TestClient],
    ana: Account,
    owner: TestClient,
    category: str,
    programs: Programs,
    finish: Callable[[], int],
    word: Json,
) -> None:
    """AC-114: el mismo fichero en dos talleres se prepara dos veces."""
    other = signed_in(ana.username)
    theirs = upload_word(other, category)
    told = preparation(other, theirs)
    assert (told["state"], told["has_pdf"]) == ("pending", False)

    assert finish() == 1
    assert len(pdfs(app_container.settings)) == 2
    trash(owner, word)
    assert owner.delete(url(word)).status_code == 204

    assert other.get(url(theirs, "/pdf")).content == programs.office.converted
    assert len(pages(app_container, theirs)) == 1
