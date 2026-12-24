"""Ayudas para preparar documentos: programas simulados y PDF inventados (TEST-R006)."""

from __future__ import annotations

import io
from collections.abc import Callable, Mapping
from pathlib import Path

import sqlalchemy as sa
from documents_support import Json, a_pdf, url
from fastapi.testclient import TestClient
from identity_support import FakeClock
from pypdf import PdfWriter

from app.container import Container
from app.contexts.documents.application.text_extraction import FileReaders
from app.contexts.documents.ports.preparation import PdfTexts
from app.shared.programs import Engine, StopRequested
from app.worker.runner import JobRunner

PDFTOTEXT = Engine("pdftotext", "25.03.0")
TESSERACT = Engine("tesseract", "5.5.0")
NATIVE = "Apriete de la culata: 90 Nm, según la tabla"
SCANNED = ""

Hook = Callable[[], object]


def nothing() -> None:
    return None


class FakePdf:
    """Cada PDF se reconoce por lo que lleva dentro. `meanwhile` ocurre mientras se lee."""

    def __init__(self) -> None:
        self.texts: Mapping[bytes, list[str]] = {}
        self.has_more = False
        self.meanwhile: Hook = nothing
        self.folders: list[Path] = []

    def page_texts(self, pdf: Path, stop_requested: StopRequested) -> PdfTexts:
        content = pdf.read_bytes()
        self.meanwhile()
        found = (texts for sign, texts in self.texts.items() if sign in content)
        return PdfTexts(texts=next(found), engine=PDFTOTEXT, has_more=self.has_more)

    def draw_page(self, pdf: Path, number: int, image: Path, stop_requested: StopRequested) -> None:
        assert not list(image.parent.iterdir())
        self.folders.append(image.parent)
        image.write_text(f"página {number}", "utf-8")


class FakePhotos:
    def __init__(self) -> None:
        self.meanwhile: Hook = nothing

    def straighten(self, photo: Path, image: Path, stop_requested: StopRequested) -> None:
        self.meanwhile()
        image.write_text("foto", "utf-8")


class FakeOffice:
    """De cualquier Word sale el mismo PDF, que `FakePdf` reconoce por `converted`."""

    def __init__(self) -> None:
        self.converted = a_pdf("convertido")
        self.sources: list[bytes] = []
        self.meanwhile: Hook = nothing

    def to_pdf(self, source: Path, pdf: Path, stop_requested: StopRequested) -> None:
        self.sources.append(source.read_bytes())
        self.meanwhile()
        pdf.write_bytes(self.converted)


class FakeOcr:
    """Lee lo que ha dibujado `FakePdf`. Cada pagina puede hacer algo distinto."""

    def __init__(self) -> None:
        self.read: list[str] = []
        self.blank: set[str] = set()
        self.on_page: dict[str, Hook] = {}
        self.on_every_page: Hook = nothing
        self.on_start: Hook = nothing

    @property
    def engine(self) -> Engine:
        self.on_start()
        return TESSERACT

    def extract_text(self, image: Path, stop_requested: StopRequested) -> str:
        page = image.read_text("utf-8")
        self.on_every_page()
        self.on_page.get(page, nothing)()
        self.read.append(page)
        return "" if page in self.blank else f"Leído: {page}"


class Programs:
    """Puestos en la aplicacion en lugar de los de verdad."""

    def __init__(self, container: Container) -> None:
        self.pdf, self.photos, self.ocr = FakePdf(), FakePhotos(), FakeOcr()
        self.office = FakeOffice()
        container.file_readers = FileReaders(
            files=container.document_files,
            derived=container.derived_files,
            pdf=self.pdf,
            photos=self.photos,
            office=self.office,
        )
        container.ocr = self.ocr


def fails(error: Exception) -> Hook:
    def fail() -> None:
        raise error

    return fail


def a_worker(
    container: Container, clock: FakeClock, stop: StopRequested = lambda: False
) -> JobRunner:
    return JobRunner(container.jobs_transaction, container.job_handlers, clock, stop)


def work(worker: JobRunner) -> int:
    """Hasta que no quede nada que se pueda hacer ahora. Cuantos trabajos o tandas ha hecho."""
    done = 0
    while worker.run_next():
        done += 1
        assert done < 100
    return done


def preparation(browser: TestClient, document: Json) -> Json:
    found = browser.get(url(document))
    assert found.status_code == 200, found.text
    result: Json = found.json()["preparation"]
    return result


def pages(container: Container, document: Json) -> list[tuple[int, str, str | None]]:
    """Numero, texto y de donde ha salido."""
    query = "SELECT position, text, origin FROM document_chunk WHERE document_id = :id ORDER BY 1"
    with container.session_factory() as session:
        return [tuple(row) for row in session.execute(sa.text(query), {"id": document["id"]})]


def a_real_pdf(*texts: str) -> bytes:
    """Una pagina por texto, con letra de verdad. Las lineas se separan con saltos."""
    objects = [b"<</Type/Catalog/Pages 2 0 R>>", b""]
    objects.append(b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>")
    kids = []
    for text in texts:
        lines = [line.encode("cp1252") for line in text.split("\n")]
        shown = b" ".join(b"(" + line + b") Tj T*" for line in lines)
        content = b"BT /F1 14 Tf 20 TL 50 780 Td " + shown + b" ET"
        objects.append(b"<</Length %d>>stream\n%s\nendstream" % (len(content), content))
        resources = b"/Resources<</Font<</F1 3 0 R>>>>/Contents %d 0 R" % len(objects)
        objects.append(b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]" + resources + b">>")
        kids.append(b"%d 0 R" % len(objects))
    objects[1] = b"<</Type/Pages/Kids[%s]/Count %d>>" % (b" ".join(kids), len(kids))

    pdf = io.BytesIO(b"%PDF-1.4\n")
    pdf.seek(0, io.SEEK_END)
    places = [b"0000000000 65535 f \n"]
    for number, content in enumerate(objects, 1):
        places.append(b"%010d 00000 n \n" % pdf.tell())
        pdf.write(b"%d 0 obj\n%s\nendobj\n" % (number, content))
    index = pdf.tell()
    pdf.write(b"xref\n0 %d\n%s" % (len(places), b"".join(places)))
    pdf.write(b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % (len(places), index))
    return pdf.getvalue()


def joined(*pdfs: bytes) -> PdfWriter:
    """Para cambiarle algo, o para juntar varios."""
    writer = PdfWriter()
    for pdf in pdfs:
        writer.append(io.BytesIO(pdf))
    return writer
