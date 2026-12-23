"""Lo que recibe otro taller de una foto compartida (DOC-R016). Todas son inventadas."""

from __future__ import annotations

import io
from collections.abc import Callable

import pytest
from PIL import Image, ImageCms, ImageSequence
from PIL.PngImagePlugin import PngInfo

from app.contexts.documents.adapters.photo_metadata import without_metadata
from app.contexts.documents.domain.document import FileFormat

GPS = 0x8825
ORIENTATION = 0x0112
SECRET = b"UBICACION-INVENTADA"
XMP = b'<x:xmpmeta xmlns:x="adobe:ns:meta/">' + SECRET + b"</x:xmpmeta>"
# Lo que pegan detras algunos moviles: un video con su propia ubicacion.
VIDEO = b"\x00\x00\x00\x18ftypmp42" + SECRET + b"\xff\xd8\xff\xe1\x00\x10" + SECRET
PROFILE = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def _exif(orientation: int = 6) -> Image.Exif:
    exif = Image.Exif()
    exif[0x010F] = SECRET.decode()
    exif[ORIENTATION] = orientation
    exif.get_ifd(GPS).update({1: "N", 2: (12.0, 34.0, 56.0), 3: "E", 4: (12.0, 34.0, 56.0)})
    return exif


def _image(mode: str = "RGB") -> Image.Image:
    return Image.effect_noise((48, 32), 80).convert(mode)


def _saved(image: Image.Image, image_format: str, **options: object) -> bytes:
    content = io.BytesIO()
    image.save(content, image_format, **options)
    return content.getvalue()


def _jpeg(mode: str = "RGB", **options: object) -> bytes:
    data = {"exif": _exif(), "xmp": XMP, "comment": SECRET, "icc_profile": PROFILE}
    return _saved(_image(mode), "JPEG", **data | options) + VIDEO


def _png(mode: str = "RGB", **options: object) -> bytes:
    texts = PngInfo()
    texts.add_text("Location", SECRET.decode())
    texts.add_itxt("XML:com.adobe.xmp", XMP.decode(), zip=False)
    data = {"exif": _exif(), "pnginfo": texts, "icc_profile": PROFILE}
    return _saved(_image(mode), "PNG", **data | options) + VIDEO


def _webp(mode: str = "RGB", **options: object) -> bytes:
    data = {"exif": _exif(), "xmp": XMP, "icc_profile": PROFILE}
    return _saved(_image(mode), "WEBP", **data | options) + VIDEO


ANIMATED = {"save_all": True, "append_images": [_image(), _image()]}
JPG, PNG, WEBP = FileFormat.JPG, FileFormat.PNG, FileFormat.WEBP
PHOTOS: dict[str, tuple[FileFormat, bytes]] = {
    "jpg": (JPG, _jpeg()),
    "jpg progresivo": (JPG, _jpeg(progressive=True)),
    "jpg con puntos de control": (JPG, _jpeg(restart_marker_blocks=1)),
    "jpg en grises": (JPG, _jpeg("L", icc_profile=None)),
    "jpg de imprenta": (JPG, _jpeg("CMYK", icc_profile=None)),
    "png": (PNG, _png()),
    "png transparente": (PNG, _png("RGBA")),
    "png con paleta": (PNG, _png("P", icc_profile=None)),
    "png animado": (PNG, _png(**ANIMATED)),
    "webp": (WEBP, _webp()),
    "webp sin perdida": (WEBP, _webp(lossless=True)),
    "webp transparente": (WEBP, _webp("RGBA")),
    "webp animado": (WEBP, _webp(**ANIMATED)),
}
every_photo = pytest.mark.parametrize(("file_format", "photo"), PHOTOS.values(), ids=PHOTOS)


def _open(photo: bytes) -> Image.Image:
    return Image.open(io.BytesIO(photo))


def _frames(photo: bytes) -> list[bytes]:
    return [frame.convert("RGBA").tobytes() for frame in ImageSequence.Iterator(_open(photo))]


@every_photo
def test_others_get_the_same_image_without_the_location(
    file_format: FileFormat, photo: bytes
) -> None:
    """AC-113."""
    assert SECRET in photo and _open(photo).getexif().get_ifd(GPS)

    clean = without_metadata(photo, file_format)

    before, after = _open(photo), _open(clean)
    assert SECRET not in clean
    assert dict(after.getexif()) == {ORIENTATION: 6}
    assert not after.getexif().get_ifd(GPS)
    assert (after.format, after.mode, after.size) == (before.format, before.mode, before.size)
    for color in ("icc_profile", "adobe_transform"):
        assert after.info.get(color) == before.info.get(color)
    assert _frames(clean) == _frames(photo)


@pytest.mark.parametrize(
    ("file_format", "photo", "part"),
    [
        (
            JPG,
            _saved(_image(), "JPEG"),
            b"\xff\xdb" + (len(SECRET) + 2).to_bytes(2, "big") + SECRET,
        ),
        (
            PNG,
            _saved(_image(), "PNG"),
            len(SECRET).to_bytes(4, "big") + b"IDAT" + SECRET + bytes(4),
        ),
        (WEBP, _saved(_image(), "WEBP"), b"VP8 " + len(SECRET).to_bytes(4, "little") + SECRET),
    ],
)
def test_nothing_behind_the_image_is_kept(
    file_format: FileFormat, photo: bytes, part: bytes
) -> None:
    """Ni aunque parezca otra parte de la imagen."""
    assert SECRET not in without_metadata(photo + part, file_format)


def test_webp_announces_only_what_it_still_has() -> None:
    """Exif (8) si, por el giro. XMP (4) ya no."""
    before, after = _webp(), without_metadata(_webp(), WEBP)

    assert (before[12:16], before[20] & 0b1100) == (b"VP8X", 0b1100)
    assert (after[12:16], after[20] & 0b1100) == (b"VP8X", 0b1000)
    assert after[20] & 0b11110011 == before[20] & 0b11110011


@every_photo
def test_cleaning_twice_changes_nothing(file_format: FileFormat, photo: bytes) -> None:
    clean = without_metadata(photo, file_format)

    assert without_metadata(clean, file_format) == clean


@every_photo
def test_damaged_photo_neither_fails_nor_shows_the_location(
    file_format: FileFormat, photo: bytes
) -> None:
    """Cortada por cualquier sitio. Lo que no se entiende no se entrega."""
    for length in (*range(100), *range(100, len(photo), 7)):
        assert SECRET not in without_metadata(photo[:length], file_format)


@pytest.mark.parametrize("make", [_jpeg, _png, _webp])
@pytest.mark.parametrize(("orientation", "expected"), [(1, 1), (3, 3), (8, 8), (0, 1), (99, 1)])
def test_only_a_valid_orientation_is_kept(
    make: Callable[..., bytes], orientation: int, expected: int
) -> None:
    file_format = {_jpeg: JPG, _png: PNG, _webp: WEBP}[make]

    clean = without_metadata(make(exif=_exif(orientation)), file_format)

    assert dict(_open(clean).getexif()) == {ORIENTATION: expected}


@pytest.mark.parametrize("order", ["<", ">"])
def test_orientation_is_read_in_both_byte_orders(order: str) -> None:
    """Cada marca de movil escribe los numeros en un sentido."""
    exif = _exif(5)
    exif.endian = order

    clean = without_metadata(_jpeg(exif=exif), JPG)

    assert _open(clean).getexif()[ORIENTATION] == 5


@pytest.mark.parametrize(
    "damaged", [b"", b"II", b"II*\0\xff\xff\xff\xff", b"MM\0*\0\0\0\x08\xff\xff"]
)
def test_unreadable_data_is_the_same_as_none(damaged: bytes) -> None:
    clean = without_metadata(_jpeg(exif=b"Exif\0\0" + damaged), JPG)

    assert dict(_open(clean).getexif()) == {ORIENTATION: 1}


@pytest.mark.parametrize(
    ("file_format", "photo"),
    [
        (JPG, _saved(_image(), "JPEG")),
        (PNG, _saved(_image(), "PNG")),
        (WEBP, _saved(_image(), "WEBP")),
    ],
)
def test_photo_without_data_is_seen_the_same(file_format: FileFormat, photo: bytes) -> None:
    clean = without_metadata(photo, file_format)

    assert _frames(clean) == _frames(photo)
