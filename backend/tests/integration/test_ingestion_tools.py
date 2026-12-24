"""Con los programas de verdad: poppler y Tesseract. Los documentos los crea la propia prueba.

Donde no esten instalados, se omiten. En la imagen del worker y en la CI, si estan.
"""

from __future__ import annotations

import io
import shutil
import time
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

import pytest
import sqlalchemy as sa
from documents_support import Json, a_photo, upload
from fastapi.testclient import TestClient
from identity_support import FakeClock
from ingestion_support import a_real_pdf, a_worker, joined, pages, preparation, work
from jobs_support import job_of
from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject

from app.config import Settings
from app.container import Container
from app.contexts.documents.adapters.poppler import PopplerPdfReader
from app.platform.logging import configure_logging
from app.platform.tesseract import TesseractOcr

PROGRAMS = ("pdfinfo", "pdftotext", "pdftoppm", "tesseract")
pytestmark = pytest.mark.skipif(
    any(shutil.which(program) is None for program in PROGRAMS),
    reason=f"Falta alguno de estos programas: {', '.join(PROGRAMS)}",
)

SPANISH = """Sustituir la válvula de admisión y comprobar la presión
El cigüeñal gira según el orden de encendido del motor
Apriete específico de la culata con llave dinamométrica
Límite máximo de desgaste del disco de freno trasero
Vaciar el líquido refrigerante antes de quitar la bomba
Cada señal del sensor llega a la centralita por un cable
Aflojar los tornillos en cruz y guardar las arandelas
La correa de distribución se cambia cada diez años"""
IMAGE_FORMATS = ("JPEG", "PNG", "WEBP")
PHONE_ON_ITS_SIDE = 6
ORIENTATION = 0x0112


@pytest.fixture
def settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"ocr_enabled": True})


def never() -> bool:
    return False


def scan(folder: Path, text: str = SPANISH) -> Image.Image:
    """Como sale de un escaner: la imagen de una pagina, sin sus letras."""
    pdf = folder / "impreso.pdf"
    pdf.write_bytes(a_real_pdf(text))
    PopplerPdfReader().draw_page(pdf, 1, folder / "escaneado.pgm", never)
    with Image.open(folder / "escaneado.pgm") as image:
        return image.copy()


def scanned_pdf(*images: Image.Image) -> bytes:
    first, *rest = images
    content = io.BytesIO()
    first.save(content, "PDF", resolution=300, save_all=True, append_images=rest)
    return content.getvalue()


def content_of(writer: PdfWriter) -> bytes:
    content = io.BytesIO()
    writer.write(content)
    return content.getvalue()


def send(browser: TestClient, category: str, content: bytes, title: str = "Manual") -> Json:
    created = upload(browser, category, content, title=title)
    assert created.status_code == 201, created.text
    document: Json = created.json()
    return document


def share_of_words(found: Iterable[str], expected: str = SPANISH) -> float:
    """Que parte de las palabras se ha encontrado."""
    wanted = Counter(expected.split())
    return (wanted & Counter(" ".join(found).split())).total() / wanted.total()


def text_of(container: Container, document: Json) -> list[str]:
    return [text for _, text, _ in pages(container, document)]


# --- De principio a fin


def test_text_of_a_pdf_is_kept_page_by_page(
    app_container: Container, owner: TestClient, category: str, clock: FakeClock
) -> None:
    """AC-001. Una palabra partida al final de una linea queda entera."""
    content = a_real_pdf(
        SPANISH, "Página dos: holgura de válvulas", "El cigüe-\nñal gira en el bloque"
    )
    document = send(owner, category, content)

    assert work(a_worker(app_container, clock)) == 1

    first, second, third = pages(app_container, document)
    assert (first[0], first[2]) == (1, "native")
    assert first[1].split() == SPANISH.split()
    assert second == (2, "Página dos: holgura de válvulas", "native")
    assert third == (3, "El cigüeñal gira en el bloque", "native")
    told = preparation(owner, document)
    assert (told["state"], told["has_text"], told["is_partial"]) == ("ready", True, False)


def test_mixed_pdf_is_read_page_by_page(
    app_container: Container,
    owner: TestClient,
    category: str,
    clock: FakeClock,
    tmp_path: Path,
) -> None:
    """AC-002, AC-003 y AC-105: una con texto, otra escaneada y otra en blanco."""
    blank = Image.new("L", (1240, 1754), 255)
    scanned = scanned_pdf(scan(tmp_path), blank)
    document = send(owner, category, content_of(joined(a_real_pdf(SPANISH), scanned)))

    work(a_worker(app_container, clock))

    native, read, empty = pages(app_container, document)
    assert (native[2], read[2]) == ("native", "ocr")
    assert share_of_words([read[1]]) >= 0.9
    assert empty == (3, "", "ocr")
    told = preparation(owner, document)
    assert (told["state"], told["has_text"], told["is_partial"]) == ("ready", True, False)
    query = "SELECT DISTINCT engine, engine_version FROM document_chunk ORDER BY engine"
    with app_container.session_factory() as session:
        engines = dict(session.execute(sa.text(query)).tuples().all())
    assert set(engines) == {"pdftotext", "tesseract"}
    assert all(version[0].isdigit() for version in engines.values())


def test_photos_of_a_page_are_read(
    app_container: Container,
    owner: TestClient,
    category: str,
    clock: FakeClock,
    tmp_path: Path,
) -> None:
    """AC-004 y AC-104: en los tres formatos, y una hecha con el movil de lado."""
    page = scan(tmp_path).convert("RGB")
    photos = []
    for image_format in IMAGE_FORMATS:
        content = io.BytesIO()
        page.save(content, image_format, quality=85)
        photos.append(send(owner, category, content.getvalue()))
    exif = Image.Exif()
    exif[ORIENTATION] = PHONE_ON_ITS_SIDE
    content = io.BytesIO()
    page.rotate(90, expand=True).save(content, "JPEG", exif=exif)
    photos.append(send(owner, category, content.getvalue()))

    work(a_worker(app_container, clock))

    shares = [share_of_words(text_of(app_container, photo)) for photo in photos]
    assert min(shares) >= 0.9, shares


def test_turned_pages_are_straightened(
    app_container: Container,
    owner: TestClient,
    category: str,
    clock: FakeClock,
    tmp_path: Path,
) -> None:
    """AC-104."""
    page = scan(tmp_path)
    turned = [page.rotate(degrees, expand=True) for degrees in (90, 180)]
    document = send(owner, category, scanned_pdf(*turned))

    work(a_worker(app_container, clock))

    shares = [share_of_words([text]) for text in text_of(app_container, document)]
    assert len(shares) == 2
    assert min(shares) >= 0.9, shares


def test_photo_without_letters_has_no_text(
    app_container: Container, owner: TestClient, category: str, clock: FakeClock
) -> None:
    """AC-105."""
    document = send(owner, category, a_photo())

    work(a_worker(app_container, clock))

    told = preparation(owner, document)
    assert (told["state"], told["has_text"], told["is_partial"]) == ("ready", False, False)


def test_scan_with_a_useless_text_goes_through_the_ocr(
    app_container: Container,
    owner: TestClient,
    category: str,
    clock: FakeClock,
    tmp_path: Path,
) -> None:
    """AC-106: la capa de texto dice que cada letra es un signo que solo existe en su fuente."""
    writer = joined(a_real_pdf(SPANISH))
    meanings = DecodedStreamObject()
    meanings.set_data(
        b"begincmap 1 begincodespacerange <00> <FF> endcodespacerange "
        b"1 beginbfrange <21> <FF> <E021> endbfrange endcmap"
    )
    page = writer.pages[0]
    page["/Resources"]["/Font"]["/F1"][NameObject("/ToUnicode")] = writer._add_object(meanings)
    page.merge_page(PdfReader(io.BytesIO(scanned_pdf(scan(tmp_path)))).pages[0])
    document = send(owner, category, content_of(writer))

    work(a_worker(app_container, clock))

    [(_, text, origin)] = pages(app_container, document)
    assert origin == "ocr"
    assert share_of_words([text]) >= 0.9


def test_pdf_that_only_forbids_copying_is_read(
    app_container: Container, owner: TestClient, category: str, clock: FakeClock
) -> None:
    """AC-111."""
    writer = joined(a_real_pdf(SPANISH))
    writer.encrypt("", "inventada", permissions_flag=0, algorithm="RC4-128")
    document = send(owner, category, content_of(writer))

    work(a_worker(app_container, clock))

    assert preparation(owner, document)["state"] == "ready"
    assert share_of_words(text_of(app_container, document)) == 1


def test_files_that_cannot_be_opened_fail_once(
    app_container: Container,
    owner: TestClient,
    category: str,
    clock: FakeClock,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-201, AC-202 y AC-213."""
    configure_logging()
    whole = a_real_pdf(*[SPANISH] * 20)
    protected = joined(whole)
    protected.encrypt("inventada", algorithm="RC4-128")
    photo = a_photo()
    documents = [
        send(owner, category, content, title="Factura de Zutano")
        for content in (whole[: len(whole) // 2], content_of(protected), photo[: len(photo) // 2])
    ]

    work(a_worker(app_container, clock))

    told = [preparation(owner, document) for document in documents]
    assert [each["state"] for each in told] == ["failed"] * 3
    assert [each["reason"] for each in told] == ["damaged", "protected", "damaged"]
    assert job_of(app_container, documents[0])["attempts"] == 1
    written = capsys.readouterr().out
    for secret in ("Zutano", str(app_container.settings.storage_root), ".pdf", ".jpg", "Syntax"):
        assert secret not in written


# --- Instalacion y parada


def test_ocr_without_one_of_its_languages_waits(
    app_container: Container,
    owner: TestClient,
    category: str,
    clock: FakeClock,
    tmp_path: Path,
) -> None:
    """AC-206."""
    app_container.ocr = TesseractOcr("spa+xyz")
    document = send(owner, category, scanned_pdf(scan(tmp_path)))

    work(a_worker(app_container, clock))

    told = preparation(owner, document)
    assert (told["state"], told["reason"]) == ("pending", "unexpected_error")
    assert pages(app_container, document) == [(1, "", None)]

    # Se instala lo que faltaba y se arranca otra vez.
    repaired = Container(app_container.settings, clock)
    clock.advance(minutes=1)
    work(a_worker(repaired, clock))
    repaired.engine.dispose()

    assert preparation(owner, document)["state"] == "ready"
    assert share_of_words(text_of(app_container, document)) >= 0.9


def test_reading_stops_in_seconds_when_asked(
    app_container: Container,
    owner: TestClient,
    category: str,
    clock: FakeClock,
    tmp_path: Path,
) -> None:
    """AC-207."""
    document = send(owner, category, scanned_pdf(scan(tmp_path)))
    a_worker(app_container, clock).run_next()
    stop_at = time.monotonic() + 1

    a_worker(app_container, clock, lambda: time.monotonic() >= stop_at).run_next()

    assert time.monotonic() - stop_at < 5
    assert pages(app_container, document) == [(1, "", None)]
    assert preparation(owner, document)["state"] == "pending"
