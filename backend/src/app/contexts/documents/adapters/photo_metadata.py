"""Quitar de una foto la ubicacion y lo demas que anade el movil (DOC-R016).

No se vuelve a comprimir: se copian tal cual las partes que hacen falta para verla igual, y nada
mas. Todo lo que no se conoce se queda fuera, tambien lo que algunos moviles pegan detras de la
imagen, como el video de una foto en movimiento. Una foto danada nunca da error.
"""

from __future__ import annotations

import re
import struct
import zlib
from collections.abc import Iterator

from app.contexts.documents.domain.document import FileFormat

# El giro es lo unico que se conserva de los datos del movil: sin el se veria tumbada.
_ORIENTATION_TAG = 0x0112
_SHORT = 3
_UPRIGHT = 1
_ORIENTATIONS = range(1, 9)
_BYTE_ORDERS = {b"II": "<", b"MM": ">"}
_EXIF_HEADER = b"Exif\0\0"

_JPEG_START, _JPEG_END = b"\xff\xd8", b"\xff\xd9"
_JPEG_EXIF, _JPEG_SCAN = 0xE1, 0xDA
_JPEG_MARKER = re.compile(rb"\xff([^\x00\x01\xd0-\xd8\xff])")
# Dentro de la imagen, FF00 es un dato y FFD0 a FFD7 son puntos de control.
_JPEG_SCAN_END = re.compile(rb"\xff[^\x00\xd0-\xd7\xff]")
_JPEG_IMAGE_PARTS = {*range(0xC0, 0xD0), *range(0xDA, 0xE0)}
_JPEG_COLOR_PARTS = {0xE0: b"JFIF\0", 0xE2: b"ICC_PROFILE\0", 0xEE: b"Adobe"}

_PNG_SIGNATURE_LENGTH = 8
_PNG_PARTS = {
    *(b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"bKGD", b"hIST", b"sPLT", b"pHYs"),
    *(b"cHRM", b"gAMA", b"iCCP", b"sBIT", b"sRGB", b"cICP", b"mDCV", b"cLLI"),
    *(b"acTL", b"fcTL", b"fdAT"),
}

_WEBP_HEADER_LENGTH = 12
_WEBP_PARTS = {b"VP8X", b"VP8 ", b"VP8L", b"ALPH", b"ANIM", b"ANMF", b"ICCP"}
_WEBP_FLAGS = 8
_WEBP_HAS_EXIF, _WEBP_HAS_XMP = 0x08, 0x04


def without_metadata(photo: bytes, file_format: FileFormat) -> bytes:
    return _CLEANERS[file_format](photo)


def _clean_jpeg(photo: bytes) -> bytes:
    parts = list(_jpeg_parts(photo))
    exif = _EXIF_HEADER + _only_orientation(
        part[4:] for marker, part in parts if marker == _JPEG_EXIF
    )
    kept = (part for marker, part in parts if _is_kept_in_jpeg(marker, part))
    size = (len(exif) + 2).to_bytes(2, "big")
    return b"".join([_JPEG_START, b"\xff\xe1", size, exif, *kept, _JPEG_END])


def _jpeg_parts(photo: bytes) -> Iterator[tuple[int, bytes]]:
    position = len(_JPEG_START)
    while found := _JPEG_MARKER.search(photo, position):
        marker, start = found[1][0], found.end() - 2
        if marker == _JPEG_END[1]:
            return
        position = found.end() + int.from_bytes(photo[found.end() : found.end() + 2], "big")
        if marker == _JPEG_SCAN:
            scan_end = _JPEG_SCAN_END.search(photo, position)
            position = scan_end.start() if scan_end else len(photo)
        yield marker, photo[start:position]


def _is_kept_in_jpeg(marker: int, part: bytes) -> bool:
    if marker in _JPEG_COLOR_PARTS:
        return part[4:].startswith(_JPEG_COLOR_PARTS[marker])
    return marker in _JPEG_IMAGE_PARTS


def _clean_png(photo: bytes) -> bytes:
    parts = list(_png_parts(photo))
    exif = b"eXIf" + _only_orientation(part[8:-4] for kind, part in parts if kind == b"eXIf")
    chunk = (len(exif) - 4).to_bytes(4, "big") + exif + zlib.crc32(exif).to_bytes(4, "big")
    header, *rest = [part for kind, part in parts if kind in _PNG_PARTS] or [b""]
    return b"".join([photo[:_PNG_SIGNATURE_LENGTH], header, chunk, *rest])


def _png_parts(photo: bytes) -> Iterator[tuple[bytes, bytes]]:
    position = _PNG_SIGNATURE_LENGTH
    while position < len(photo):
        size = int.from_bytes(photo[position : position + 4], "big")
        kind = photo[position + 4 : position + 8]
        end = position + 12 + size
        yield kind, photo[position:end]
        position = len(photo) if kind == b"IEND" else end


def _clean_webp(photo: bytes) -> bytes:
    parts = list(_webp_parts(photo))
    exif = _only_orientation(part[8:] for kind, part in parts if kind == b"EXIF")
    kept = [part for kind, part in parts if kind in _WEBP_PARTS]
    if kept and kept[0].startswith(b"VP8X") and len(kept[0]) > _WEBP_FLAGS:
        # Solo las que empiezan asi pueden llevar datos, y en esa parte se anuncian.
        flags = kept[0][_WEBP_FLAGS] & ~_WEBP_HAS_XMP | _WEBP_HAS_EXIF
        kept[0] = kept[0][:_WEBP_FLAGS] + bytes([flags]) + kept[0][_WEBP_FLAGS + 1 :]
        kept.append(b"EXIF" + len(exif).to_bytes(4, "little") + exif)
    body = b"WEBP" + b"".join(kept)
    return b"RIFF" + len(body).to_bytes(4, "little") + body


def _webp_parts(photo: bytes) -> Iterator[tuple[bytes, bytes]]:
    position = _WEBP_HEADER_LENGTH
    # El tamano que anuncia, sin contar sus dos primeros datos. Lo que haya detras no es la foto.
    photo = photo[: 8 + int.from_bytes(photo[4:8], "little")]
    while position < len(photo):
        size = int.from_bytes(photo[position + 4 : position + 8], "little")
        end = position + 8 + size + size % 2
        yield photo[position : position + 4], photo[position:end]
        position = end


def _only_orientation(exifs: Iterator[bytes]) -> bytes:
    """Unos datos Exif nuevos, con el giro de los primeros que haya y nada mas."""
    orientation = _orientation_of(next(exifs, b"").removeprefix(_EXIF_HEADER))
    entry = (_ORIENTATION_TAG, _SHORT, 1, orientation, 0)
    return struct.pack(">2sHIHHHIHHI", b"MM", 42, 8, 1, *entry, 0)


def _orientation_of(exif: bytes) -> int:
    order = _BYTE_ORDERS.get(exif[:2])
    if order is None:
        return _UPRIGHT
    try:
        [start] = struct.unpack_from(f"{order}4xI", exif)
        [count] = struct.unpack_from(f"{order}H", exif, start)
        for index in range(count):
            tag, value = struct.unpack_from(f"{order}H6xH", exif, start + 2 + index * 12)
            if tag == _ORIENTATION_TAG:
                return value if value in _ORIENTATIONS else _UPRIGHT
    except struct.error:
        # Los datos estan cortados: se ve como si no los tuviera.
        return _UPRIGHT
    return _UPRIGHT


_CLEANERS = {
    FileFormat.JPG: _clean_jpeg,
    FileFormat.PNG: _clean_png,
    FileFormat.WEBP: _clean_webp,
}
