"""La copia de un Word o un Excel con la que se crea su PDF: fotos reducidas y hojas ajustadas."""

from __future__ import annotations

import io
from collections.abc import Mapping
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from PIL import Image, ImageCms

from app.contexts.documents.adapters import office_for_pdf

ORIENTATION = 0x0112
FIT = b'<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>'
LANDSCAPE = b'<pageSetup paperSize="9" orientation="landscape" fitToWidth="1" fitToHeight="0"/>'
SHEET = "xl/worksheets/sheet1.xml"


@pytest.fixture(autouse=True)
def _pillow_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    """El programa lo cambia para su propio proceso: aqui hay que devolverlo."""
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", Image.MAX_IMAGE_PIXELS)


def copied(folder: Path, parts: Mapping[str, bytes]) -> dict[str, bytes]:
    document, copy = folder / "original", folder / "copia"
    with ZipFile(document, "w", ZIP_DEFLATED) as archive:
        for name, content in parts.items():
            archive.writestr(name, content)
    before = document.read_bytes()

    assert office_for_pdf.main(str(document), str(copy)) == 0

    assert document.read_bytes() == before
    with ZipFile(copy) as archive:
        assert archive.testzip() is None
        return {name: archive.read(name) for name in archive.namelist()}


def a_photo(image: Image.Image, image_format: str, **options: object) -> bytes:
    content = io.BytesIO()
    image.save(content, image_format, **options)
    return content.getvalue()


def opened(content: bytes) -> Image.Image:
    return Image.open(io.BytesIO(content))


# --- Fotos


def test_big_photos_are_reduced_and_the_rest_is_left_alone(tmp_path: Path) -> None:
    """Una es apaisada y la otra vertical: cuenta el lado mayor."""
    wide = a_photo(Image.new("RGB", (3200, 1000), "red"), "JPEG")
    tall = a_photo(Image.new("RGBA", (500, 1601), (255, 0, 0, 128)), "PNG")
    fits = a_photo(Image.new("RGB", (1600, 1600), "blue"), "JPEG")
    parts = {
        "[Content_Types].xml": b"<Types/>",
        "word/document.xml": "<w>Válvula</w>".encode() * 100_000,
        "word/media/image1.JPG": wide,
        "word/media/image2.png": tall,
        "word/media/image3.jpeg": fits,
    }

    copy = copied(tmp_path, parts)

    assert list(copy) == list(parts)
    wide_copy, tall_copy = (opened(copy[f"word/media/image{name}"]) for name in ("1.JPG", "2.png"))
    assert (wide_copy.format, wide_copy.size) == ("JPEG", (1600, 500))
    assert (tall_copy.format, tall_copy.size, tall_copy.mode) == ("PNG", (500, 1600), "RGBA")
    for name in ("[Content_Types].xml", "word/document.xml", "word/media/image3.jpeg"):
        assert copy[name] == parts[name]


def test_reduced_photo_keeps_its_turn_and_its_colours(tmp_path: Path) -> None:
    exif = Image.Exif()
    exif[ORIENTATION] = 6
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    photo = a_photo(Image.new("RGB", (2000, 1000)), "JPEG", exif=exif, icc_profile=profile)

    copy = opened(copied(tmp_path, {"word/media/a.jpg": photo})["word/media/a.jpg"])

    assert copy.size == (1600, 800)
    assert copy.getexif()[ORIENTATION] == 6
    assert copy.info["icc_profile"] == profile


@pytest.mark.parametrize("mode", ["1", "P"])
def test_drawing_with_few_colours_is_smoothed(tmp_path: Path, mode: str) -> None:
    """Con solo sus dos colores, las lineas finas de un esquema desaparecerian."""
    drawing = Image.new("RGB", (3200, 3200), "white")
    drawing.paste("black", (0, 1601, 3200, 1602))

    photo = a_photo(drawing.convert(mode), "PNG")
    copy = opened(copied(tmp_path, {"word/media/a.png": photo})["word/media/a.png"])

    column = [copy.convert("L").getpixel((800, row)) for row in range(copy.height)]
    assert copy.size == (1600, 1600)
    assert 0 < min(column) < 255


@pytest.mark.parametrize("name", ["cortada", "otra cosa", "vacia"])
def test_photo_that_is_not_understood_is_left_as_it_is(tmp_path: Path, name: str) -> None:
    whole = a_photo(Image.effect_noise((2000, 1700), 80), "PNG")
    content = {"cortada": whole[: len(whole) // 2], "otra cosa": b"un texto", "vacia": b""}[name]

    assert copied(tmp_path, {"word/media/a.png": content}) == {"word/media/a.png": content}


# --- Hojas


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (b"", b""),
        (b'<sheetPr codeName="H"><tabColor rgb="FF"/></sheetPr><cols/>', b""),
        (b'<sheetPr><pageSetUpPr fitToPage="0"/></sheetPr>', b'<pageSetup scale="50"/>'),
    ],
)
def test_sheet_is_fitted_to_the_width_of_the_page(
    tmp_path: Path, before: bytes, after: bytes
) -> None:
    """AC-007. Lo nuevo va detras de lo que hubiera, que es lo que cuenta."""
    data = b"<sheetData><row/></sheetData>"
    sheet = b"<worksheet>" + before + data + after + b"</worksheet>\n"

    copy = copied(tmp_path, {SHEET: sheet})[SHEET]

    assert copy == b"<worksheet>" + before + FIT + data + after + LANDSCAPE + b"</worksheet>\n"


def test_sheet_with_a_prefix_in_its_tags_is_fitted_too(tmp_path: Path) -> None:
    sheet = b'<x:worksheet xmlns:x="y"><x:sheetData/></x:worksheet>'

    copy = copied(tmp_path, {"xl/worksheets/Hoja.XML": sheet})["xl/worksheets/Hoja.XML"]

    assert b'<x:sheetPr><x:pageSetUpPr fitToPage="1"/></x:sheetPr><x:sheetData/>' in copy
    assert b'<x:pageSetup paperSize="9" ' in copy
    assert copy.endswith(b' fitToHeight="0"/></x:worksheet>')


@pytest.mark.parametrize("fit", [b'fitToPage="1"', b"autoPageBreaks='0' fitToPage = 'true'"])
def test_sheet_with_its_own_fit_is_left_alone(tmp_path: Path, fit: bytes) -> None:
    """AC-110."""
    head = b"<worksheet><sheetPr><pageSetUpPr " + fit + b"/></sheetPr>"
    parts = {SHEET: head + b"<sheetData/></worksheet>"}

    assert copied(tmp_path, parts) == parts


def test_only_the_sheets_are_fitted(tmp_path: Path) -> None:
    """Un texto que se parece a una hoja, y una hoja que solo es un grafico."""
    parts = {
        "xl/sharedStrings.xml": b"<sheetData></worksheet>",
        "xl/worksheets/_rels/sheet1.xml.rels": b"<sheetData></worksheet>",
        "xl/chartsheets/sheet2.xml": b"<chartsheet/>",
        "xl/worksheets/sheet3.xml": b"<worksheet/>",
    }

    assert copied(tmp_path, parts) == parts


# --- Dañados


def test_damaged_document_is_told_apart(tmp_path: Path) -> None:
    whole = tmp_path / "entero"
    with ZipFile(whole, "w", ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", b"culata" * 1_000)
        archive.writestr("[Content_Types].xml", b"<Types/>")
    content = whole.read_bytes()
    middle = content.index(b"word/document.xml") + 25
    broken = {
        "cortado": content[: len(content) // 2],
        "otra cosa": b"un texto",
        "roto por dentro": content[:middle] + b"\xff" * 8 + content[middle + 8 :],
    }

    for name, damaged in broken.items():
        document = tmp_path / name
        document.write_bytes(damaged)
        code = office_for_pdf.main(str(document), str(tmp_path / "copia"))
        assert code == office_for_pdf.DAMAGED, name


def test_problem_with_the_disk_is_not_a_damaged_document(tmp_path: Path) -> None:
    """Sin sitio para la copia, o sin el original."""
    document = tmp_path / "original"
    with ZipFile(document, "w") as archive:
        archive.writestr("word/document.xml", b"culata")

    with pytest.raises(OSError, match="copia"):
        office_for_pdf.main(str(document), str(tmp_path / "no existe" / "copia"))
    with pytest.raises(FileNotFoundError):
        office_for_pdf.main(str(tmp_path / "otro"), str(tmp_path / "copia"))
