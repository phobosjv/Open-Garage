"""Reconocer un fichero por su contenido (DOC-R014, SEC-R009). Todos son inventados."""

from __future__ import annotations

import io
from tempfile import SpooledTemporaryFile
from zipfile import ZIP_BZIP2, ZIP_DEFLATED, ZIP_LZMA, ZIP_STORED, ZipFile

import pytest
from PIL import Image

from app.contexts.documents.adapters.file_formats import detect_charset, identify
from app.contexts.documents.domain.document import FileFormat, InvalidFileError

PDF = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n1 0 obj\n<<>>\nendobj\n%%EOF"
WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"
WORD_WITH_MACROS = "application/vnd.ms-word.document.macroEnabled.main+xml"
EXCEL_WITH_MACROS = "application/vnd.ms-excel.sheet.macroEnabled.main+xml"
MACROS = "application/vnd.ms-office.vbaProject"
OLD_MACROS = "application/vnd.ms-excel.macrosheet+xml"
OLD_WORD = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(600)
PROGRAM = b"MZ\x90\x00\x03\x00\x00\x00\x04\x00\x00\x00\xff\xff" + bytes(600)
WEB_PAGE = b"<!doctype html><html><script>alert(1)</script></html>"
DRAWING = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'

NOT_ADMITTED = (
    "Solo se admiten PDF, fotos (JPG, PNG, WebP), texto (.txt), Word (.docx) y Excel (.xlsx)"
)


def an_image(image_format: str) -> bytes:
    content = io.BytesIO()
    Image.new("RGB", (4, 3), "red").save(content, image_format)
    return content.getvalue()


def a_zip(*names: str, listing: str | None = None, compression: int = ZIP_DEFLATED) -> bytes:
    content = io.BytesIO()
    with ZipFile(content, "w", compression) as archive:
        if listing is not None:
            archive.writestr("[Content_Types].xml", listing)
        for name in names:
            archive.writestr(name, "contenido inventado")
    return content.getvalue()


def an_office_file(*types: str, names: tuple[str, ...] = (), **options: int) -> bytes:
    parts = "".join(f'<Override PartName="/p{i}" ContentType="{t}"/>' for i, t in enumerate(types))
    listing = f'<?xml version="1.0" encoding="UTF-8"?><Types>{parts}</Types>'
    return a_zip(*names, listing=listing, **options)


ADMITTED = {
    "pdf": (PDF, "manual.pdf", FileFormat.PDF),
    "pdf con espacios": (b"\r\n  " + PDF, "manual.pdf", FileFormat.PDF),
    "pdf con marca": (b"\xef\xbb\xbf" + PDF, "manual.pdf", FileFormat.PDF),
    "pdf llamado foto": (PDF, "foto.jpg", FileFormat.PDF),
    "pdf llamado texto": (PDF, "notas.txt", FileFormat.PDF),
    "jpg": (an_image("JPEG"), "foto.jpg", FileFormat.JPG),
    "png": (an_image("PNG"), "foto.png", FileFormat.PNG),
    "webp": (an_image("WEBP"), "foto.webp", FileFormat.WEBP),
    "webp llamado png": (an_image("WEBP"), "foto.png", FileFormat.WEBP),
    "docx": (an_office_file(WORD), "guia.docx", FileFormat.DOCX),
    "docx llamado zip": (an_office_file(WORD), "guia.zip", FileFormat.DOCX),
    "xlsx": (an_office_file(EXCEL), "pares.xlsx", FileFormat.XLSX),
    "txt": (b"Par de apriete: 90 Nm\r\n", "NOTAS.TXT", FileFormat.TXT),
    "txt con una web": (WEB_PAGE, "pagina.txt", FileFormat.TXT),
    "txt que habla de pdf": (b"Empieza por %PDF-1.4", "notas.txt", FileFormat.TXT),
}
REJECTED = {
    "programa": (PROGRAM, "manual.pdf"),
    "programa llamado txt": (PROGRAM, "manual.txt"),
    "web": (WEB_PAGE, "pagina.html"),
    "web llamada pdf": (WEB_PAGE + b"%PDF-1.4", "manual.pdf"),
    "svg": (DRAWING, "esquema.svg"),
    "svg llamado png": (DRAWING, "esquema.png"),
    "zip": (a_zip("manual.pdf"), "manuales.zip"),
    "zip llamado docx": (a_zip("word/document.xml"), "guia.docx"),
    "zip llamado txt": (a_zip("notas.txt"), "notas.txt"),
    "word antiguo": (OLD_WORD, "guia.doc"),
    "presentacion": (an_office_file("presentationml.presentation.main+xml"), "a.pptx"),
    "docx cortado": (an_office_file(WORD)[:-30], "guia.docx"),
    "texto sin su extension": (b"Par de apriete", "notas.md"),
    "txt en el nombre": (b"Par de apriete", "txt"),
}
WITH_MACROS = {
    "docm": an_office_file(WORD_WITH_MACROS, MACROS, names=("word/vbaProject.bin",)),
    "xlsm": an_office_file(EXCEL_WITH_MACROS, MACROS, names=("xl/vbaProject.bin",)),
    "sin macros todavia": an_office_file(EXCEL_WITH_MACROS),
    "escondidas por nombre": an_office_file(WORD, names=("word/VBAPROJECT.BIN",)),
    "escondidas por tipo": an_office_file(WORD, MACROS, names=("word/imagen.png",)),
    "de las antiguas": an_office_file(EXCEL, OLD_MACROS),
}


@pytest.mark.parametrize(("content", "name", "expected"), ADMITTED.values(), ids=ADMITTED)
def test_format_comes_from_the_content(content: bytes, name: str, expected: FileFormat) -> None:
    """AC-003, AC-111 y AC-217: el nombre solo cuenta en un texto."""
    assert identify(io.BytesIO(content), name) is expected


@pytest.mark.parametrize("in_memory", [10, 1_000_000])
def test_format_is_found_wherever_the_upload_is(in_memory: int) -> None:
    """Lo subido llega en memoria o, si es grande, en un fichero temporal."""
    with SpooledTemporaryFile(in_memory) as upload:
        upload.write(an_office_file(WORD))

        assert identify(upload, "guia.docx") is FileFormat.DOCX  # type: ignore[arg-type]
        assert not upload.closed


@pytest.mark.parametrize(("content", "name"), REJECTED.values(), ids=REJECTED)
def test_other_files_are_not_admitted(content: bytes, name: str) -> None:
    """AC-206."""
    with pytest.raises(InvalidFileError) as rejected:
        identify(io.BytesIO(content), name)

    assert rejected.value.message == NOT_ADMITTED
    assert rejected.value.details == {"fields": ["file"]}


@pytest.mark.parametrize("content", WITH_MACROS.values(), ids=WITH_MACROS)
@pytest.mark.parametrize("name", ["libro.xlsm", "libro.xlsx", "libro.docx"])
def test_macros_are_not_admitted(content: bytes, name: str) -> None:
    """AC-206: tampoco con la extension cambiada."""
    with pytest.raises(InvalidFileError, match="No se admiten documentos con macros"):
        identify(io.BytesIO(content), name)


@pytest.mark.parametrize("name", ["manual.pdf", "notas.txt"])
def test_empty_file_is_not_admitted(name: str) -> None:
    """AC-206."""
    with pytest.raises(InvalidFileError, match="El fichero está vacío"):
        identify(io.BytesIO(), name)


def test_huge_part_list_is_not_unpacked() -> None:
    """Un ZIP de pocos KB puede ocupar gigas al descomprimirlo."""
    bomb = a_zip(listing=WORD + " " * 50_000_000)
    assert len(bomb) < 100_000

    with pytest.raises(InvalidFileError, match="Solo se admiten"):
        identify(io.BytesIO(bomb), "guia.docx")


@pytest.mark.parametrize("compression", [ZIP_BZIP2, ZIP_LZMA])
def test_compression_that_office_does_not_use_is_not_admitted(compression: int) -> None:
    """Con ellas, un fichero diminuto podria ocupar toda la memoria del servidor."""
    content = an_office_file(WORD, compression=compression)

    with pytest.raises(InvalidFileError, match="Solo se admiten"):
        identify(io.BytesIO(content), "guia.docx")


@pytest.mark.parametrize("compression", [ZIP_STORED, ZIP_DEFLATED])
def test_damaged_office_file_is_only_not_admitted(compression: int) -> None:
    """Danado por cualquier sitio, o se reconoce o se rechaza. La aplicacion no falla."""
    content = an_office_file(WORD, names=("word/document.xml",), compression=compression)
    outcomes = set()
    for position in range(len(content)):
        damaged = bytearray(content)
        damaged[position] ^= 0xFF
        try:
            outcomes.add(str(identify(io.BytesIO(damaged), "guia.docx")))
        except InvalidFileError:
            outcomes.add("rechazado")

    assert outcomes == {"docx", "rechazado"}


@pytest.mark.parametrize(
    ("content", "charset"),
    [
        ("señal".encode(), "utf-8"),
        ("\ufeffseñal".encode(), "utf-8"),
        ("señal".encode("cp1252"), "windows-1252"),
        ("señal".encode("cp850"), "windows-1252"),
        (b"\x81\x8d\x8f\x90\x9d", "windows-1252"),
        ("señal".encode("utf-16"), "utf-16"),
        (b"\xfe\xff" + "señal".encode("utf-16-be"), "utf-16"),
        (b"Fin de un texto de MS-DOS\r\n\x1a", "utf-8"),
        # La letra queda partida entre dos lecturas.
        (b"a" * (1024 * 1024 - 1) + "ñ".encode(), "utf-8"),
        ("señal".encode("utf-16-le"), None),
        (b"\xff\xfe" + "señal".encode("utf-16-le")[:-1], None),
        (b"texto\x00con un nulo", None),
        (b"a" * (1024 * 1024) + b"\x00", None),
    ],
)
def test_charset_of_a_text(content: bytes, charset: str | None) -> None:
    """AC-112."""
    assert detect_charset(io.BytesIO(content)) == charset
