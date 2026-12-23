"""Las fotos de portada en el disco (VEH-R010). Son dibujos inventados (TEST-R006)."""

from __future__ import annotations

import io
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from struct import pack

import pytest
from PIL import Image, ImageCms

from app.config import Settings
from app.container import Container
from app.contexts.vehicles.adapters import photos as photo_files
from app.contexts.vehicles.domain.photo import (
    InvalidPhotoError,
    TooManyPixelsError,
    UnreadablePhotoError,
)
from app.contexts.vehicles.ports.photos import VehiclePhotos
from app.shared.errors import ValidationError

ORIENTATION, MAKER, LOCATION = 0x0112, 0x010F, 0x8825
RED, BLUE = (200, 30, 30), (30, 30, 200)


@pytest.fixture
def photos(container: Container) -> VehiclePhotos:
    return container.vehicle_photo_files


def _drawing(size: tuple[int, int] = (800, 600)) -> Image.Image:
    """La mitad de arriba roja y la de abajo azul: se nota si se gira o se deforma."""
    drawing = Image.new("RGB", size, BLUE)
    drawing.paste(RED, (0, 0, size[0], size[1] // 2))
    return drawing


def _saved(image: Image.Image, kind: str = "JPEG", **options: object) -> bytes:
    content = io.BytesIO()
    image.save(content, kind, **options)
    return content.getvalue()


def _phone_data(orientation: int = 1) -> Image.Exif:
    exif = Image.Exif()
    exif[ORIENTATION], exif[MAKER] = orientation, "Movil inventado"
    exif.get_ifd(LOCATION).update({1: "N", 2: (40.0, 20.0, 3.5)})
    return exif


def _on_disk(settings: Settings) -> list[Path]:
    return [path for path in settings.storage_root.rglob("*") if path.is_file()]


def _assert_similar(found: object, expected: tuple[int, int, int], margin: int = 12) -> None:
    assert isinstance(found, tuple)
    assert all(abs(a - b) <= margin for a, b in zip(found, expected, strict=True)), found


def _assert_upright(photos: VehiclePhotos, path: str, size: tuple[int, int]) -> None:
    with Image.open(photos.locate(path)) as photo:
        assert (photo.format, photo.mode, photo.size) == ("JPEG", "RGB", size)
        width, height = photo.size
        _assert_similar(photo.getpixel((width // 2, height // 4)), RED)
        _assert_similar(photo.getpixel((width // 2, height * 3 // 4)), BLUE)


def test_photo_is_reduced_and_loses_everything_else(photos: VehiclePhotos) -> None:
    """AC-015: ni la ubicacion, ni el comentario, ni nada que no sea la imagen."""
    srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    extras = {
        "exif": _phone_data(),
        "icc_profile": srgb,
        "comment": b"secreto",
        "xmp": b"<secreto/>",
    }
    content = _saved(_drawing((4000, 3000)), **extras) + b"secreto detras de la imagen"

    path = photos.save(content)

    _assert_upright(photos, path, (1200, 900))
    kept = photos.locate(path).read_bytes()
    for private in (b"secreto", b"Movil", b"Exif", b"ICC_PROFILE"):
        assert (private in content, private in kept) == (True, False)
    with Image.open(io.BytesIO(kept)) as photo:
        assert set(photo.info) == {"jfif", "jfif_version", "jfif_unit", "jfif_density"}
    assert len(kept) < 100_000


def test_comment_is_lost_also_without_a_colour_profile(photos: VehiclePhotos) -> None:
    """AC-015: Pillow lo copia por su cuenta al guardar."""
    path = photos.save(_saved(_drawing(), comment=b"secreto"))

    assert b"secreto" not in photos.locate(path).read_bytes()


@pytest.mark.parametrize("orientation", range(1, 9))
def test_photo_is_straightened(photos: VehiclePhotos, orientation: int) -> None:
    """AC-115: guardada en cada una de las ocho posturas, llega siempre derecha."""
    undo = {
        2: Image.Transpose.FLIP_LEFT_RIGHT,
        3: Image.Transpose.ROTATE_180,
        4: Image.Transpose.FLIP_TOP_BOTTOM,
        5: Image.Transpose.TRANSPOSE,
        6: Image.Transpose.ROTATE_90,
        7: Image.Transpose.TRANSVERSE,
        8: Image.Transpose.ROTATE_270,
    }
    # Con una esquina verde, para distinguir tambien una foto en espejo.
    drawing = _drawing((2400, 1800))
    drawing.paste((30, 200, 30), (0, 0, 600, 450))
    as_stored = drawing.transpose(undo[orientation]) if orientation in undo else drawing

    path = photos.save(_saved(as_stored, exif=_phone_data(orientation)))

    _assert_upright(photos, path, (1200, 900))
    with Image.open(photos.locate(path)) as photo:
        _assert_similar(photo.getpixel((100, 100)), (30, 200, 30))
        _assert_similar(photo.getpixel((1100, 100)), RED)


@pytest.mark.parametrize(
    ("size", "reduced"), [((4000, 2992), (1200, 900)), ((400, 300), (400, 300))]
)
def test_almost_exact_and_small_photos(
    photos: VehiclePhotos, size: tuple[int, int], reduced: tuple[int, int]
) -> None:
    """AC-116."""
    _assert_upright(photos, photos.save(_saved(_drawing(size))), reduced)


def test_nothing_is_stretched(photos: VehiclePhotos) -> None:
    """AC-116: un cuadrado sigue siendo un cuadrado."""
    drawing = Image.new("RGB", (4040, 3000), "white")
    drawing.paste((0, 0, 0), (400, 300, 2800, 2700))

    path = photos.save(_saved(drawing, quality=95))

    with Image.open(photos.locate(path)) as photo:
        left, top, right, bottom = photo.convert("L").point(lambda v: 255 * (v < 128)).getbbox()
    assert abs((right - left) - (bottom - top)) <= 1


def test_black_and_white_and_print_colours(photos: VehiclePhotos) -> None:
    """AC-117."""
    grey = photos.save(_saved(Image.new("L", (400, 300), 120)))
    cmyk = photos.save(_saved(_drawing((400, 300)).convert("CMYK")))

    with Image.open(photos.locate(grey)) as photo:
        _assert_similar(photo.getpixel((200, 150)), (120, 120, 120))
    _assert_upright(photos, cmyk, (400, 300))


def _swapped_profile() -> bytes:
    """Un perfil en el que el rojo y el azul estan cambiados: se nota si se tiene en cuenta."""
    profile = bytearray(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
    entries = {bytes(profile[at : at + 4]): at + 4 for at in range(132, 132 + 12 * 20, 12)}
    red, blue = entries[b"rXYZ"], entries[b"bXYZ"]
    profile[red : red + 8], profile[blue : blue + 8] = (
        profile[blue : blue + 8],
        profile[red : red + 8],
    )
    return bytes(profile)


def test_colour_profile_of_the_phone_is_applied(photos: VehiclePhotos) -> None:
    """AC-117: al quitar el perfil, los colores ya estan convertidos."""
    path = photos.save(_saved(Image.new("RGB", (400, 300), RED), icc_profile=_swapped_profile()))

    with Image.open(photos.locate(path)) as photo:
        _assert_similar(photo.getpixel((200, 150)), BLUE)


def test_damaged_phone_data_do_not_spoil_the_photo(photos: VehiclePhotos) -> None:
    """Ni un perfil de color sin sentido, ni unos datos del movil estropeados."""
    good = _saved(_drawing(), exif=_phone_data())
    location = good.index(b"Movil") - 20
    damaged = good[:location] + b"\xff" * 16 + good[location + 16 :]

    for content in (damaged, _saved(_drawing(), icc_profile=b"no es un perfil")):
        _assert_upright(photos, photos.save(content), (800, 600))


def _header_only(width: int, height: int) -> bytes:
    """Un JPG que solo dice cuanto mide. Abrirlo de verdad pediria esa memoria."""
    small = _saved(_drawing((400, 300)))
    return small.replace(pack(">HH", 300, 400), pack(">HH", height, width), 1)


def _refused() -> dict[str, tuple[bytes, type[ValidationError]]]:
    photo = _saved(_drawing())
    return {
        "vacio": (b"", UnreadablePhotoError),
        "texto": (b"esto no es una foto", UnreadablePhotoError),
        "png": (_saved(_drawing(), "PNG"), UnreadablePhotoError),
        "webp": (_saved(_drawing(), "WEBP"), UnreadablePhotoError),
        "cortada": (photo[: len(photo) // 2], UnreadablePhotoError),
        "cuadrada": (_saved(_drawing((600, 600))), InvalidPhotoError),
        "vertical": (_saved(_drawing((600, 800))), InvalidPhotoError),
        "girada": (_saved(_drawing(), exif=_phone_data(6)), InvalidPhotoError),
        "4.101 pixeles": (_header_only(4101, 3076), TooManyPixelsError),
        "50 megapixeles": (_header_only(8160, 6120), TooManyPixelsError),
        "la mayor posible": (_header_only(65_500, 49_125), TooManyPixelsError),
        "png enorme": (_huge_png(), UnreadablePhotoError),
    }


def _huge_png() -> bytes:
    small = _saved(Image.new("1", (8, 8)), "PNG")
    return small.replace(pack(">II", 8, 8), pack(">II", 8160, 6120), 1)


@pytest.mark.parametrize("case", _refused())
def test_refused_photo_leaves_nothing_on_disk(
    photos: VehiclePhotos, settings: Settings, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    """AC-216 y AC-220: las enormes se rechazan sin llegar a abrirlas."""
    content, reason = _refused()[case]
    if reason is TooManyPixelsError or "enorme" in case:
        monkeypatch.setattr(Image.core, "new", lambda *_: pytest.fail("se ha abierto"))

    with pytest.raises(reason):
        photos.save(content)

    assert _on_disk(settings) == []


def test_each_photo_has_its_own_file(photos: VehiclePhotos, settings: Settings) -> None:
    """Dos coches con la misma foto: quitarla de uno no la borra del otro."""
    first, second = (photos.save(_saved(_drawing())) for _ in range(2))

    photos.delete(first)
    photos.delete(first)

    assert _on_disk(settings) == [photos.locate(second)]
    assert photos.free_bytes() > 0


def test_photos_are_reduced_one_at_a_time(
    photos: VehiclePhotos, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Varias a la vez podrian agotar la memoria del servidor."""
    working, most = [], []

    def slow(content: bytes) -> bytes:
        working.append(content)
        most.append(len(working))
        time.sleep(0.02)
        working.pop()
        return content

    monkeypatch.setattr(photo_files, "_reduced", slow)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(photos.save, [b"foto"] * 8))

    assert most == [1] * 8
