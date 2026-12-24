"""Word y Excel con LibreOffice de verdad. Los documentos los crea la propia prueba.

Donde no este instalado, se omiten. En la imagen del worker y en la CI, si esta.
"""

from __future__ import annotations

import io
import os
import shutil
import threading
import time
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from documents_support import Json, upload, url
from fastapi.testclient import TestClient
from identity_support import FakeClock
from ingestion_support import a_worker, pages, preparation, work
from jobs_support import job_of
from office_support import (
    INSIDE,
    a_table,
    a_word,
    a_word_that_looks_outside,
    a_word_with_photos,
    an_excel,
    an_excel_that_looks_outside,
    cell,
    paragraph,
    running,
)
from PIL import Image
from pypdf import PdfReader

from app.container import Container
from app.contexts.documents.adapters import office
from app.contexts.documents.adapters.office import LibreOfficeConverter
from app.contexts.documents.domain.preparation import Obstacle, PreparationFailedError
from app.platform.programs import ProgramNotInstalledError
from app.shared.programs import ProgramFailedError, ProgramStoppedError

PROGRAMS = ("soffice", "pdfinfo", "pdftotext")
real = pytest.mark.skipif(
    any(shutil.which(program) is None for program in PROGRAMS),
    reason=f"Falta alguno de estos programas: {', '.join(PROGRAMS)}",
)
posix = pytest.mark.skipif(os.name != "posix", reason="Los programas solo se ejecutan en Linux")

Convert = Callable[[bytes, str], Json]


@pytest.fixture
def convert(
    app_container: Container, owner: TestClient, category: str, clock: FakeClock
) -> Convert:
    """Lo sube y lo prepara."""

    def prepare(content: bytes, name: str) -> Json:
        created = upload(owner, category, content, name)
        assert created.status_code == 201, created.text
        work(a_worker(app_container, clock))
        document: Json = created.json()
        return document

    return prepare


@pytest.fixture
def pdf_of(owner: TestClient) -> Callable[[Json], PdfReader]:
    def read(document: Json) -> PdfReader:
        answer = owner.get(url(document, "/pdf"))
        assert answer.status_code == 200, answer.text
        return PdfReader(io.BytesIO(answer.content))

    return read


def a_photo_of(width: int, height: int) -> bytes:
    content = io.BytesIO()
    Image.effect_noise((width // 8, height // 8), 80).resize((width, height)).save(content, "JPEG")
    return content.getvalue()


# --- Word


@real
def test_word_is_seen_with_its_text_and_its_photos(
    app_container: Container,
    owner: TestClient,
    convert: Convert,
    pdf_of: Callable[[Json], PdfReader],
) -> None:
    """AC-006 y AC-109, con pocas fotos."""
    texts = ["Sustituir la válvula de admisión", "Girar el cigüeñal según la señal"]
    content = a_word_with_photos(texts, [a_photo_of(4000, 3000), a_photo_of(800, 600)])

    document = convert(content, "guia.docx")

    told = preparation(owner, document)
    assert (told["state"], told["has_text"], told["has_pdf"]) == ("ready", True, True)
    first = pages(app_container, document)[0]
    assert (first[1].splitlines()[:2], first[2]) == (texts, "native")
    photos = [photo for page in pdf_of(document).pages for photo in page.images]
    # Las paginas de un PDF pueden compartir la lista de imagenes.
    sizes = {photo.name: photo.image.size for photo in photos}
    assert sorted(sizes.values()) == [(800, 600), (1600, 1200)]
    assert owner.get(url(document, "/file")).content == content


@real
def test_usual_letters_have_an_equivalent(
    convert: Convert, pdf_of: Callable[[Json], PdfReader]
) -> None:
    """Con otras de distinto ancho, cambiarian las lineas y las paginas."""
    equivalents = {
        "Calibri": "Carlito",
        "Cambria": "Caladea",
        "Arial": "LiberationSans",
        "Times New Roman": "LiberationSerif",
        "Courier New": "LiberationMono",
    }
    body = "".join(paragraph(f"Escrito con {font}", font) for font in equivalents)

    document = convert(a_word(body), "letras.docx")

    fonts = pdf_of(document).pages[0]["/Resources"]["/Font"]
    names = [str(font.get_object()["/BaseFont"]) for font in fonts.values()]
    used = {name.partition("+")[2].removesuffix("-Regular") for name in names}
    assert used == set(equivalents.values())


# --- Excel


@real
def test_wide_sheet_keeps_its_columns_together(
    app_container: Container, convert: Convert, pdf_of: Callable[[Json], PdfReader]
) -> None:
    """AC-007: 300 filas de 20 columnas."""
    document = convert(an_excel(a_table(300, 20)), "pares.xlsx")

    found = [text.split() for _, text, _ in pages(app_container, document)]
    assert len(found) > 1
    for words in found:
        assert {word.partition("c")[2] for word in words} == {str(n) for n in range(1, 21)}
    assert len({word for words in found for word in words}) == 300 * 20
    pdf = pdf_of(document)
    # Las etiquetas de accesibilidad multiplican lo que ocupa.
    assert "/StructTreeRoot" not in pdf.trailer["/Root"]
    for page in pdf.pages:
        assert page.mediabox.width > page.mediabox.height


@real
def test_sheet_that_says_how_to_fit_is_respected(
    convert: Convert, pdf_of: Callable[[Json], PdfReader]
) -> None:
    """AC-110: entera en una sola pagina, y vertical."""
    fit = '<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>'
    page = '<pageSetup orientation="portrait" fitToWidth="1" fitToHeight="1"/>'

    document = convert(an_excel(a_table(150, 6), before=fit, after=page), "pares.xlsx")

    [only] = pdf_of(document).pages
    assert only.mediabox.width < only.mediabox.height


@real
def test_previous_setup_of_a_sheet_does_not_win(
    convert: Convert, pdf_of: Callable[[Json], PdfReader]
) -> None:
    """La copia no quita lo que hubiera: cuenta lo ultimo."""
    before = '<sheetPr><tabColor rgb="FFFF0000"/><pageSetUpPr fitToPage="0"/></sheetPr>'
    after = '<pageSetup paperSize="8" scale="200" orientation="portrait"/>'

    document = convert(an_excel(a_table(5, 20), before=before, after=after), "pares.xlsx")

    [only] = pdf_of(document).pages
    assert only.mediabox.width > only.mediabox.height


# --- Lo que no debe hacer


class Web(HTTPServer):
    """Una web en el propio equipo, que apunta lo que le piden."""

    def __init__(self) -> None:
        self.asked: list[str] = []
        super().__init__(("127.0.0.1", 0), _Answer)


class _Answer(BaseHTTPRequestHandler):
    server: Web

    def do_GET(self) -> None:
        self.server.asked.append(self.path)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"SECRETO")

    def __getattr__(self, name: str) -> object:
        """Lo mismo para cualquier otra peticion: HEAD, OPTIONS, PROPFIND..."""
        if name.startswith("do_"):
            return self.do_GET
        raise AttributeError(name)

    def log_message(self, *_: object) -> None:
        pass


@pytest.fixture
def web() -> Iterator[Web]:
    server = Web()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


@real
@pytest.mark.parametrize(
    ("create", "name"),
    [(a_word_that_looks_outside, "guia.docx"), (an_excel_that_looks_outside, "pares.xlsx")],
)
def test_nothing_outside_the_document_is_opened(
    app_container: Container,
    convert: Convert,
    pdf_of: Callable[[Json], PdfReader],
    web: Web,
    tmp_path: Path,
    create: Callable[[str], bytes],
    name: str,
) -> None:
    """AC-208. Lo de fuera existe y se puede abrir: si no aparece, es que no lo ha mirado."""
    (tmp_path / "secreto.txt").write_text("SECRETO")
    (tmp_path / "secreto.docx").write_bytes(a_word(paragraph("SECRETO")))
    (tmp_path / "secreto.xlsx").write_bytes(an_excel(f"<row>{cell('SECRETO')}</row>"))
    (tmp_path / "secreto.jpg").write_bytes(a_photo_of(400, 300))

    for base in (tmp_path.as_uri(), f"http://127.0.0.1:{web.server_port}"):
        document = convert(create(base), name)

        text = " ".join(text for _, text, _ in pages(app_container, document))
        assert INSIDE in text
        assert "SECRETO" not in text
        assert not any(page.images for page in pdf_of(document).pages)
    assert web.asked == []


# --- Cuando no se puede


@real
def test_damaged_word_fails_once(
    app_container: Container, owner: TestClient, convert: Convert
) -> None:
    """AC-201: es un Word por fuera, pero le falta el final."""
    document = convert(a_word(paragraph("Culata") + "<w:p><w:r>"), "guia.docx")

    assert job_of(app_container, document) == {
        "state": "failed",
        "attempts": 1,
        "reason": "damaged",
    }
    assert preparation(owner, document)["has_pdf"] is False


@real
def test_conversion_stops_in_seconds_when_asked(
    app_container: Container, owner: TestClient, category: str, clock: FakeClock
) -> None:
    """AC-207."""
    long = a_word("".join(paragraph(f"Paso {number}") for number in range(40_000)))
    document = upload(owner, category, long, "guia.docx").json()
    stop_at = time.monotonic() + 2

    a_worker(app_container, clock, lambda: time.monotonic() >= stop_at).run_next()

    assert 0 <= time.monotonic() - stop_at < 5
    told = job_of(app_container, document)
    assert (told["state"], told["attempts"], told["reason"]) == ("pending", 0, None)
    assert preparation(owner, document)["has_pdf"] is False
    assert running("soffice") == []


FakeSoffice = Callable[[str], None]


@pytest.fixture
def fake_soffice(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeSoffice:
    """Un programa con el mismo nombre, que hace lo que se le diga."""

    def install(script: str) -> None:
        program = tmp_path / "programas" / "soffice"
        program.parent.mkdir()
        program.write_text(f"#!/bin/sh\n{script}\n")
        program.chmod(0o755)
        monkeypatch.setenv("PATH", f"{program.parent}:{os.environ['PATH']}")

    return install


def convert_now(folder: Path, stop: Callable[[], bool] = lambda: False) -> None:
    source, pdf = folder / "guia.docx", folder / "guia.pdf"
    source.write_bytes(a_word(paragraph("Culata")))
    try:
        LibreOfficeConverter().to_pdf(source, pdf, stop)
    finally:
        assert not pdf.exists()


@posix
@pytest.mark.parametrize(
    ("script", "obstacle", "can_retry"),
    [
        ("sleep 987 & sleep 987", Obstacle.TOO_COMPLEX, True),
        ("kill -9 $$", Obstacle.TOO_COMPLEX, False),
        ("echo 'Error: source file could not be loaded' >&2; exit 1", Obstacle.DAMAGED, False),
        ("echo 'Error: source file could not be loaded' >&2; exit 0", Obstacle.DAMAGED, False),
    ],
)
def test_failure_of_the_program_is_explained(
    tmp_path: Path,
    fake_soffice: FakeSoffice,
    monkeypatch: pytest.MonkeyPatch,
    script: str,
    obstacle: Obstacle,
    can_retry: bool,
) -> None:
    """AC-203 y AC-204."""
    monkeypatch.setattr(office, "_SECONDS", 3)
    fake_soffice(script)

    with pytest.raises(PreparationFailedError) as failure:
        convert_now(tmp_path)

    assert (failure.value.obstacle, failure.value.can_retry) == (obstacle, can_retry)
    assert running("sleep 987") == []


@posix
@pytest.mark.parametrize(
    ("script", "error"),
    [
        ("exit 77", ProgramFailedError),
        ("exit 0", FileNotFoundError),
        ("exit 127", ProgramNotInstalledError),
    ],
)
def test_what_is_not_the_fault_of_the_document_is_tried_again(
    tmp_path: Path, fake_soffice: FakeSoffice, script: str, error: type[Exception]
) -> None:
    """Tambien si dice que ha ido bien y no hay PDF."""
    fake_soffice(script)

    with pytest.raises(error):
        convert_now(tmp_path)


@posix
def test_both_steps_share_the_time(
    tmp_path: Path, fake_soffice: FakeSoffice, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(office, "_SECONDS", 3)
    monkeypatch.setattr(office, "_COPIER", ("sh", "-c", "sleep 2"))
    fake_soffice("sleep 987")
    start = time.monotonic()

    with pytest.raises(PreparationFailedError):
        convert_now(tmp_path)

    assert time.monotonic() - start < 4


@posix
@pytest.mark.parametrize("copier", ["true", "sleep 987"])
def test_conversion_does_not_go_on_if_the_worker_has_to_stop(
    tmp_path: Path, fake_soffice: FakeSoffice, monkeypatch: pytest.MonkeyPatch, copier: str
) -> None:
    """En ninguno de los dos pasos."""
    monkeypatch.setattr(office, "_SECONDS", 3)
    monkeypatch.setattr(office, "_COPIER", ("sh", "-c", copier))
    fake_soffice("sleep 987")

    with pytest.raises(ProgramStoppedError):
        convert_now(tmp_path, lambda: True)


def test_missing_disk_is_not_a_damaged_word(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        LibreOfficeConverter().to_pdf(tmp_path / "guia.docx", tmp_path / "guia.pdf", lambda: False)
