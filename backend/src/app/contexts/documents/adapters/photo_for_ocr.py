"""Deja una foto lista para el OCR: en gris, derecha y sin mas detalle del necesario.

python -I photo_for_ocr.py FOTO IMAGEN

Es un programa aparte, para que una foto enorme no agote la memoria del worker. Por eso no
importa nada de la aplicacion.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageOps

DAMAGED = 3
_MAX_SIZE = (5_000, 5_000)
_WHITE = (255, 255, 255, 255)
_FROM_16_TO_8_BITS = 1 / 256
# Lo que lanza Pillow con un fichero danado.
_UNREADABLE = (OSError, SyntaxError, ValueError, EOFError, IndexError)


def main(photo: str, image: str) -> int:
    # Hay moviles con fotos mayores de lo que Pillow da por bueno, y aqui la memoria tiene tope.
    Image.MAX_IMAGE_PIXELS = None
    with Path(photo).open("rb") as file:
        try:
            ready = _straighten(Image.open(file))
        except _UNREADABLE:
            return DAMAGED
    ready.save(image)
    return 0


def _straighten(photo: Image.Image) -> Image.Image:
    # En un JPG, lee directamente una version reducida: gasta mucha menos memoria.
    photo.draft("L", _MAX_SIZE)
    # En ella misma: con una copia haria falta el doble.
    ImageOps.exif_transpose(photo, in_place=True)
    ready = _in_gray(photo)
    ready.thumbnail(_MAX_SIZE)
    return ready


def _in_gray(photo: Image.Image) -> Image.Image:
    """Lo transparente se ve blanco, como el papel."""
    if photo.mode.startswith("I"):
        return photo.point(lambda value: value * _FROM_16_TO_8_BITS).convert("L")
    if photo.has_transparency_data:
        paper = Image.new("RGBA", photo.size, _WHITE)
        return Image.alpha_composite(paper, photo.convert("RGBA")).convert("L")
    return photo.convert("L")


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
