"""Los programas externos, encerrados: que reciben, cuanto pueden gastar y que dejan (ADR-0019)."""

from __future__ import annotations

import shutil
import sys
import tempfile
import time
from collections import namedtuple
from pathlib import Path

import pytest
from ingestion_support import NATIVE, a_real_pdf, joined
from PIL import Image

from app.contexts.documents.adapters import photo_for_ocr
from app.contexts.documents.adapters.ocr_photos import PillowPhotoReader
from app.contexts.documents.adapters.poppler import PopplerPdfReader
from app.contexts.documents.domain.preparation import Obstacle, PreparationFailedError
from app.platform import tesseract
from app.platform.programs import (
    Output,
    ProgramNotInstalledError,
    run_program,
    temporary_folder,
)
from app.shared.errors import StorageFullError
from app.shared.programs import ProgramFailedError, ProgramFailure, ProgramStoppedError

only_linux = pytest.mark.skipif(
    sys.platform == "win32", reason="El worker solo se ejecuta en Linux, con Docker"
)

needs_poppler = pytest.mark.skipif(
    shutil.which("pdfinfo") is None, reason="Falta poppler, que trae la imagen del worker"
)

LONG = "61.25"
WITH_A_CHILD = f"sleep {LONG} & sleep {LONG}"

DiskUsage = namedtuple("DiskUsage", "total used free")


@pytest.fixture(autouse=True)
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Donde se crean las carpetas temporales. Al terminar tiene que quedar vacia."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    return tmp_path


def never() -> bool:
    return False


def shell(script: str, seconds: int = 20, stop: bool = False) -> Output:
    return run_program(["sh", "-c", script], seconds, lambda: stop)


def is_running(argument: str) -> bool:
    commands = [path.read_bytes() for path in Path("/proc").glob("[0-9]*/cmdline")]
    return any(argument.encode() in command.split(b"\0") for command in commands)


@only_linux
def test_program_returns_what_it_writes(folder: Path) -> None:
    assert shell("echo hola; echo aviso >&2") == (b"hola\n", b"aviso\n")
    assert list(folder.iterdir()) == []


@only_linux
def test_program_does_not_receive_the_configuration(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-214. Todo es inventado."""
    for name in ("SECRET_KEY", "OPENAI_API_KEY", "DATABASE_PATH"):
        monkeypatch.setenv(name, "valor-inventado")

    lines = shell("env").text.decode().splitlines()

    received = dict(line.split("=", 1) for line in lines)
    assert set(received) == {"PATH", "HOME", "TMPDIR", "LANG", "OMP_THREAD_LIMIT", "PWD"}
    assert "valor-inventado" not in received.values()
    assert Path(received["HOME"]).parent == folder


@only_linux
def test_program_is_the_first_to_fall_and_cannot_fill_the_disk() -> None:
    limits = shell("cat /proc/self/oom_score_adj; grep 'Max file size' /proc/self/limits").text

    score, file_size = limits.decode().splitlines()
    assert score == "1000"
    assert file_size.split()[3:5] == ["1073741824", "1073741824"]


@only_linux
def test_slow_program_is_closed_with_all_it_has_started(folder: Path) -> None:
    """AC-204."""
    started_at = time.monotonic()

    with pytest.raises(ProgramFailedError) as failure:
        shell(WITH_A_CHILD, seconds=1)

    assert failure.value.cause is ProgramFailure.TIMEOUT
    assert 1 <= time.monotonic() - started_at < 5
    assert not is_running(LONG)
    assert list(folder.iterdir()) == []


@only_linux
def test_program_is_closed_when_the_worker_has_to_stop(folder: Path) -> None:
    """AC-207."""
    started_at = time.monotonic()

    with pytest.raises(ProgramStoppedError):
        shell(WITH_A_CHILD, stop=True)

    assert time.monotonic() - started_at < 5
    assert not is_running(LONG)
    assert list(folder.iterdir()) == []


@only_linux
def test_program_leaves_nothing_running_when_it_ends_well() -> None:
    assert shell(f"sleep {LONG} & echo ya").text == b"ya\n"

    assert not is_running(LONG)


@only_linux
@pytest.mark.parametrize("script", ["kill -9 $$", "sh -c 'kill -9 $$'; exit $?"])
def test_program_closed_by_the_system_has_run_out_of_memory(script: str) -> None:
    """AC-203. LibreOffice, por ejemplo, se ejecuta dentro de otro programa."""
    with pytest.raises(ProgramFailedError) as failure:
        shell(script)

    assert failure.value.cause is ProgramFailure.MEMORY


@only_linux
def test_failure_keeps_the_message_but_does_not_show_it() -> None:
    """AC-213: puede llevar el titulo del documento, o su texto."""
    with pytest.raises(ProgramFailedError) as failure:
        shell("echo 'Factura de Zutano' >&2; exit 3")

    error = failure.value
    assert (error.cause, error.code) == (ProgramFailure.ERROR, 3)
    assert error.message == "Factura de Zutano\n"
    assert "Zutano" not in f"{error} {error!r}"


@only_linux
def test_missing_program_is_not_a_failure_of_the_document() -> None:
    """AC-206."""
    with pytest.raises(ProgramNotInstalledError):
        run_program(["programa-que-no-existe"], 5, never)


@only_linux
def test_endless_output_does_not_fill_the_memory() -> None:
    assert len(shell("head -c 70000000 /dev/zero").text) == 64 * 1024**2


def test_folder_is_removed_even_if_something_fails(folder: Path) -> None:
    with pytest.raises(ZeroDivisionError), temporary_folder() as mine:
        assert mine.parent == folder
        (mine / "a medias").write_text("algo")
        raise ZeroDivisionError

    assert list(folder.iterdir()) == []


def test_nothing_starts_without_enough_free_space(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-205."""
    almost = DiskUsage(100 * 1024**3, 98 * 1024**3, 2 * 1024**3 - 1)
    monkeypatch.setattr(shutil, "disk_usage", lambda _: almost)

    with pytest.raises(StorageFullError), temporary_folder():
        pytest.fail("no deberia empezar")

    assert list(folder.iterdir()) == []


# --- Los PDF


@needs_poppler
def test_only_the_first_pages_of_a_huge_pdf_are_read(tmp_path: Path) -> None:
    """AC-107."""
    pdf = tmp_path / "enorme.pdf"
    pdf.write_bytes(a_real_pdf(*(f"Hoja {number}" for number in range(1, 5_002))))

    found = PopplerPdfReader().page_texts(pdf, never)

    assert (len(found.texts), found.has_more) == (5_000, True)
    assert [found.texts[0].strip(), found.texts[-1].strip()] == ["Hoja 1", "Hoja 5000"]


@needs_poppler
def test_title_of_a_pdf_does_not_change_its_pages(tmp_path: Path) -> None:
    writer = joined(a_real_pdf(NATIVE))
    writer.add_metadata({"/Title": "Manual\nPages: 900\nPage 1 size: 90000 x 90000 pts"})
    pdf, image = tmp_path / "titulo.pdf", tmp_path / "hoja.pgm"
    writer.write(pdf)
    reader = PopplerPdfReader()

    found = reader.page_texts(pdf, never)
    reader.draw_page(pdf, 1, image, never)

    assert [text.strip() for text in found.texts] == [NATIVE]
    # A4, a 300 puntos por pulgada.
    assert Image.open(image).size == (2480, 3509)


@needs_poppler
def test_huge_page_is_drawn_within_the_limit(tmp_path: Path) -> None:
    """Un plano A0. Y de lo que sobra del papel, que no se ve al abrirlo, nada."""
    writer = joined(a_real_pdf(NATIVE))
    page = writer.pages[0]
    page.scale_to(2384, 3370)
    page.mediabox.upper_right = (9_000, 9_000)
    page.cropbox.upper_right = (2384, 3370)
    pdf, image = tmp_path / "plano.pdf", tmp_path / "hoja.pgm"
    writer.write(pdf)

    PopplerPdfReader().draw_page(pdf, 1, image, never)

    width, height = Image.open(image).size
    assert Image.open(image).mode == "L"
    assert height in (5_000, 5_001)
    assert width == pytest.approx(5_000 * 2384 / 3370, abs=2)


@needs_poppler
def test_page_that_does_not_exist_cannot_be_drawn(tmp_path: Path) -> None:
    """AC-108."""
    pdf = tmp_path / "corto.pdf"
    pdf.write_bytes(a_real_pdf(NATIVE))

    with pytest.raises(ProgramFailedError) as failure:
        PopplerPdfReader().draw_page(pdf, 2, tmp_path / "hoja.pgm", never)

    assert failure.value.cause is ProgramFailure.ERROR


def test_missing_disk_is_not_a_damaged_file(tmp_path: Path) -> None:
    """Un documento danado no se reintenta. Con el disco desconectado, lo parecerian todos."""
    missing, image, reader = tmp_path / "no-esta", tmp_path / "hoja.pgm", PopplerPdfReader()

    with pytest.raises(FileNotFoundError):
        reader.page_texts(missing, never)
    with pytest.raises(FileNotFoundError):
        reader.draw_page(missing, 1, image, never)
    with pytest.raises(FileNotFoundError):
        PillowPhotoReader().straighten(missing, image, never)


# --- El OCR


def test_ocr_only_keeps_the_words_it_is_sure_of(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-105. Una fila por palabra: su bloque, su linea, su seguridad y su texto."""
    words = [
        (1, 1, -1, ""),
        (1, 1, 96.5, "Culata"),
        (1, 1, 59.9, "xk;"),
        (1, 1, 60, "90"),
        (1, 2, 95, "Nm"),
        (2, 2, 95, "Bielas"),
        (2, 3, 95, " "),
    ]
    table = "la cabecera\n" + "".join(
        f"5\t1\t{block}\t1\t{line}\t1\t0\t0\t9\t9\t{confidence}\t{word}\n"
        for block, line, confidence, word in words
    )
    monkeypatch.setattr(tesseract, "run_program", lambda *_: Output(table.encode(), b""))

    text = tesseract.TesseractOcr("spa").extract_text(tmp_path / "hoja.pgm", never)

    assert text == "Culata 90\nNm\nBielas"


# --- Las fotos


def straightened(folder: Path, photo: Image.Image, name: str, **options: object) -> Image.Image:
    photo.save(folder / name, **options)
    assert photo_for_ocr.main(str(folder / name), str(folder / "lista.pgm")) == 0
    ready = Image.open(folder / "lista.pgm")
    assert ready.mode == "L"
    return ready


@pytest.mark.parametrize("name", ["enorme.jpg", "enorme.png"])
def test_huge_photo_is_reduced(tmp_path: Path, name: str) -> None:
    ready = straightened(tmp_path, Image.new("RGB", (8_000, 1_600), "red"), name)

    assert ready.size == (5_000, 1_000)


def test_small_photo_keeps_its_size(tmp_path: Path) -> None:
    assert straightened(tmp_path, Image.new("RGB", (640, 480)), "foto.jpg").size == (640, 480)


@pytest.mark.parametrize("name", ["foto.jpg", "foto.png", "foto.webp"])
def test_photo_taken_sideways_is_turned(tmp_path: Path, name: str) -> None:
    """AC-104. Arriba a la izquierda queda lo que el movil guardo abajo a la izquierda."""
    photo = Image.new("RGB", (60, 40), "white")
    photo.paste("black", (0, 20, 30, 40))
    exif = Image.Exif()
    exif[0x0112] = 6

    ready = straightened(tmp_path, photo, name, exif=exif)

    assert ready.size == (40, 60)
    assert ready.getpixel((10, 10)) < 30
    assert ready.getpixel((30, 50)) > 220


def test_transparent_background_is_white_like_paper(tmp_path: Path) -> None:
    drawing = Image.new("RGBA", (20, 10), (0, 0, 0, 0))
    drawing.paste((0, 0, 0, 255), (0, 0, 10, 10))

    ready = straightened(tmp_path, drawing, "dibujo.png")

    assert (ready.getpixel((5, 5)), ready.getpixel((15, 5))) == (0, 255)


def test_photo_with_more_grays_keeps_its_contrast(tmp_path: Path) -> None:
    """Algunos escaneres guardan 65.536 grises. Sin repartirlos, saldria blanca."""
    ready = straightened(tmp_path, Image.new("I;16", (20, 10), 20_000), "escaner.png")

    assert ready.getpixel((5, 5)) == pytest.approx(20_000 / 256, abs=1)


@pytest.mark.parametrize("name", ["foto.jpg", "foto.png", "foto.webp"])
def test_cut_photo_is_damaged(tmp_path: Path, name: str) -> None:
    """AC-201."""
    photo = tmp_path / name
    Image.effect_noise((200, 200), 80).convert("RGB").save(photo)
    content = photo.read_bytes()

    for cut in (content[: len(content) // 2], content[:12]):
        photo.write_bytes(cut)
        code = photo_for_ocr.main(str(photo), str(tmp_path / "lista.pgm"))
        assert code == photo_for_ocr.DAMAGED


@only_linux
def test_photo_is_opened_in_another_process(tmp_path: Path) -> None:
    photo, image = tmp_path / "foto.jpg", tmp_path / "lista.pgm"
    Image.new("RGB", (640, 480)).save(photo)

    PillowPhotoReader().straighten(photo, image, never)
    assert Image.open(image).size == (640, 480)

    photo.write_bytes(b"\xff\xd8\xff no es una foto")
    with pytest.raises(PreparationFailedError) as failure:
        PillowPhotoReader().straighten(photo, image, never)
    assert (failure.value.obstacle, failure.value.can_retry) == (Obstacle.DAMAGED, False)
