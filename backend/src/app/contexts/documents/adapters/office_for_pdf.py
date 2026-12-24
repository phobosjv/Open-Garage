"""La copia de un Word o un Excel con la que se crea su PDF. El original no se toca (ING-R001).

python -I office_for_pdf.py DOCUMENTO COPIA

Reduce las fotos grandes: sin eso, un Word con fotos de movil agota la memoria. Y ajusta las hojas
de calculo al ancho de la pagina: sin eso, sus columnas se reparten en varias (ADR-0019).

Es un programa aparte, por si es la propia copia la que agota la memoria. Por eso no importa nada
de la aplicacion.
"""

from __future__ import annotations

import io
import re
import shutil
import sys
import zlib
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from PIL import Image

DAMAGED = 3
_MAX_SIZE = (1_600, 1_600)
_PHOTOS = (".jpg", ".jpeg", ".png")
_PHOTO_QUALITY = 85
# Lo que un movil anota en la foto: como esta girada y sus colores.
_NOTES = ("exif", "icc_profile")
_SHEETS = "xl/worksheets/"

# Algunos programas ponen un prefijo a todas las etiquetas.
_SHEET_DATA = re.compile(rb"<((?:[\w.-]+:)?)sheetData\b")
_OWN_FIT = re.compile(rb"""<(?:[\w.-]+:)?pageSetUpPr\b[^>]*\bfitToPage\s*=\s*["'](?:1|true)["']""")
_FIT = b'<%bsheetPr><%bpageSetUpPr fitToPage="1"/></%bsheetPr>'
_LANDSCAPE = b'<%bpageSetup paperSize="9" orientation="landscape" fitToWidth="1" fitToHeight="0"/>'

# Con alguna parte rota, cortada, con contrasena o comprimida de una forma que Office no usa.
_UNREADABLE = (BadZipFile, zlib.error, EOFError, RuntimeError)
# Lo que lanza Pillow con una foto danada, o que no es lo que dice su nombre.
_UNREADABLE_PHOTO = (OSError, SyntaxError, ValueError, EOFError, IndexError, KeyError)


def main(document: str, copy: str) -> int:
    # Una foto enorme agota aqui la memoria, y no en la conversion.
    Image.MAX_IMAGE_PIXELS = None
    try:
        with (
            ZipFile(document) as source,
            ZipFile(copy, "w", ZIP_DEFLATED, compresslevel=1) as target,
        ):
            for part in source.namelist():
                _copy_part(source, target, part)
    except _UNREADABLE:
        return DAMAGED
    return 0


def _copy_part(source: ZipFile, target: ZipFile, part: str) -> None:
    name = part.lower()
    if name.endswith(_PHOTOS):
        target.writestr(part, _reduced(source.read(part)))
    elif name.startswith(_SHEETS) and name.endswith(".xml"):
        target.writestr(part, _fitted(source.read(part)))
    else:
        with source.open(part) as content, target.open(part, "w", force_zip64=True) as copy:
            shutil.copyfileobj(content, copy)


def _reduced(photo: bytes) -> bytes:
    """Una que no se entiende se deja como esta: no es motivo para quedarse sin el documento."""
    try:
        with Image.open(io.BytesIO(photo)) as image:
            return photo if max(image.size) <= max(_MAX_SIZE) else _smaller(image)
    except _UNREADABLE_PHOTO:
        return photo


def _smaller(image: Image.Image) -> bytes:
    image_format = image.format
    notes = {note: image.info[note] for note in _NOTES if note in image.info}
    # En un JPG, lee directamente una version reducida: gasta mucha menos memoria.
    image.draft("RGB", _MAX_SIZE)
    # Con una lista de colores no se puede suavizar, y las letras quedarian rotas.
    ready = image.convert("RGBA") if image.mode in ("1", "P") else image
    ready.thumbnail(_MAX_SIZE)
    content = io.BytesIO()
    ready.save(content, image_format, quality=_PHOTO_QUALITY, **notes)
    return content.getvalue()


def _fitted(sheet: bytes) -> bytes:
    """Apaisada y al ancho de un A4, salvo que ya diga como ajustarse.

    LibreOffice se queda con lo ultimo que lee: no hace falta quitar lo que hubiera.
    """
    data = _SHEET_DATA.search(sheet)
    if data is None or _OWN_FIT.search(sheet, 0, data.start()):
        return sheet
    prefix, start = data[1], data.start()
    end = sheet.rindex(b"</%bworksheet" % prefix)
    whole = memoryview(sheet)
    fit, landscape = _FIT % (prefix, prefix, prefix), _LANDSCAPE % prefix
    return b"".join((whole[:start], fit, whole[start:end], landscape, whole[end:]))


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
