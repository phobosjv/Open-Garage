"""Que es un fichero segun su contenido, se llame como se llame (DOC-R014, SEC-R009)."""

from __future__ import annotations

import codecs
import re
import zlib
from functools import partial
from typing import BinaryIO
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile

from app.contexts.documents.domain.document import FileFormat, InvalidFileError

_HEAD_BYTES = 1024
_CHUNK_BYTES = 1024 * 1024
_LONGEST_PART_LIST_BYTES = 1024 * 1024

_SIGNATURES = (
    # Algunos programas dejan espacios o una marca de texto antes de la cabecera del PDF.
    (re.compile(rb"[\0\s\xef\xbb\xbf]*%PDF-"), FileFormat.PDF),
    (re.compile(rb"\xff\xd8\xff"), FileFormat.JPG),
    (re.compile(rb"\x89PNG\r\n\x1a\n"), FileFormat.PNG),
    (re.compile(rb"RIFF.{4}WEBP", re.DOTALL), FileFormat.WEBP),
)

# Word y Excel son un ZIP con una lista de sus partes. La principal dice cual de los dos es.
_ZIP_SIGNATURE = b"PK\x03\x04"
_PART_LIST = "[Content_Types].xml"
_MAIN_PARTS = {
    "wordprocessingml.document.main+xml": FileFormat.DOCX,
    "spreadsheetml.sheet.main+xml": FileFormat.XLSX,
}
_MACRO_SIGNS = ("vbaproject", "macroenabled", "macrosheet")
# Las unicas que usa Office. Con otra, un fichero de 300 bytes puede ocupar gigas al abrirlo: Python
# descomprime de golpe todo lo que lee, sin atender al tope.
_OFFICE_COMPRESSIONS = (ZIP_STORED, ZIP_DEFLATED)
# Danado, sin lista de partes o con contrasena.
_UNREADABLE_ZIP = (BadZipFile, KeyError, RuntimeError, ValueError, EOFError, OSError, zlib.error)

_UTF_16_MARKS = (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)
_OLD_WINDOWS = "windows-1252"
# Un texto no los lleva. Se admiten los saltos, y el fin de fichero de los textos de MS-DOS.
_BINARY_CHARACTERS = re.compile(r"[\x00-\x08\x0e-\x19\x1b-\x1f\x7f]")


def identify(content: BinaryIO, name: str) -> FileFormat:
    content.seek(0)
    head = content.read(_HEAD_BYTES)
    if not head:
        raise InvalidFileError("El fichero está vacío")
    for signature, file_format in _SIGNATURES:
        if signature.match(head):
            return file_format
    if head.startswith(_ZIP_SIGNATURE) and (office := _office_format(content)):
        return office
    # Un texto no tiene ninguna marca: es lo unico en que cuenta el nombre.
    if name.lower().endswith(".txt") and detect_charset(content):
        return FileFormat.TXT
    raise InvalidFileError(
        "Solo se admiten PDF, fotos (JPG, PNG, WebP), texto (.txt), Word (.docx) y Excel (.xlsx)"
    )


def detect_charset(content: BinaryIO) -> str | None:
    """None si no es un texto. Lo que no es Unicode se toma por un texto antiguo de Windows."""
    content.seek(0)
    is_utf_16 = content.read(2) in _UTF_16_MARKS
    candidates = ("utf-16",) if is_utf_16 else ("utf-8", _OLD_WINDOWS)
    return next((charset for charset in candidates if _is_text(content, charset)), None)


def _is_text(content: BinaryIO, charset: str) -> bool:
    content.seek(0)
    chunks = iter(partial(content.read, _CHUNK_BYTES), b"")
    # Windows deja cinco valores sin letra. Aparecen en textos de MS-DOS, que tambien valen.
    errors = "replace" if charset == _OLD_WINDOWS else "strict"
    try:
        texts = codecs.iterdecode(chunks, charset, errors)
        return not any(_BINARY_CHARACTERS.search(text) for text in texts)
    except UnicodeDecodeError:
        return False


def _office_format(content: BinaryIO) -> FileFormat | None:
    try:
        with ZipFile(content) as archive:
            names = " ".join(archive.namelist()).lower()
            if archive.getinfo(_PART_LIST).compress_type not in _OFFICE_COMPRESSIONS:
                return None
            with archive.open(_PART_LIST) as file:
                # Con tope: un ZIP pequeno puede ocupar gigas al descomprimirlo.
                parts = file.read(_LONGEST_PART_LIST_BYTES + 1)
    except _UNREADABLE_ZIP:
        return None
    if len(parts) > _LONGEST_PART_LIST_BYTES:
        return None
    types = parts.decode("utf-8", "replace").lower()
    if any(sign in names or sign in types for sign in _MACRO_SIGNS):
        raise InvalidFileError("No se admiten documentos con macros")
    return next((found for main, found in _MAIN_PARTS.items() if main in types), None)
