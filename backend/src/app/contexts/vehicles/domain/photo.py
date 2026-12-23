"""Foto de portada de un coche: que se admite y como queda (VEH-R009 y VEH-R010)."""

from __future__ import annotations

from app.shared.errors import FileTooLargeError, NotFoundError, ValidationError

_MAX_PHOTO_MB = 1
MAX_PHOTO_BYTES = _MAX_PHOTO_MB * 1024**2
# El disco se comparte con otros programas del servidor. Es el mismo margen de los documentos.
MIN_FREE_BYTES = 2 * 1024**3

_MAX_SIDE = 4_100
_MAX_WIDTH = 1_200
_RATIO_WIDTH, _RATIO_HEIGHT = 4, 3
_RATIO_TOLERANCE = 0.01


class InvalidPhotoError(ValidationError):
    """La foto no se admite. El mensaje dice que le falla."""


class UnreadablePhotoError(InvalidPhotoError):
    def __init__(self) -> None:
        super().__init__("La foto debe ser un JPG que se pueda abrir")


class TooManyPixelsError(InvalidPhotoError):
    def __init__(self) -> None:
        side = f"{_MAX_SIDE:,}".replace(",", ".")
        super().__init__(
            f"La foto es demasiado grande. Redúcela a {side} píxeles de lado como mucho"
        )


class PhotoTooHeavyError(FileTooLargeError):
    def __init__(self) -> None:
        super().__init__(_MAX_PHOTO_MB, "La foto")


class PhotoNotFoundError(NotFoundError):
    def __init__(self) -> None:
        super().__init__("El coche no tiene foto")


def reduced_size(width: int, height: int) -> tuple[int, int]:
    """El mayor marco 4:3 que cabe en la foto, sin pasar del maximo ni ampliarla.

    Se mira antes de abrir la imagen: una enorme ocuparia toda la memoria del servidor.
    """
    if max(width, height) > _MAX_SIDE:
        raise TooManyPixelsError
    expected, found = height * _RATIO_WIDTH, width * _RATIO_HEIGHT
    if abs(found - expected) > expected * _RATIO_TOLERANCE:
        raise InvalidPhotoError("Recorta la foto en proporción 4:3, en horizontal")
    unit = min(width / _RATIO_WIDTH, height / _RATIO_HEIGHT, _MAX_WIDTH / _RATIO_WIDTH)
    return round(unit * _RATIO_WIDTH), round(unit * _RATIO_HEIGHT)
