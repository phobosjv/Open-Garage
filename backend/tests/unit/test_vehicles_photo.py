"""Que foto de portada se admite y de que tamano queda (VEH-R010), sin abrir ninguna."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.contexts.vehicles.domain.photo import (
    InvalidPhotoError,
    PhotoNotFoundError,
    PhotoTooHeavyError,
    UnreadablePhotoError,
    reduced_size,
)
from app.contexts.vehicles.domain.vehicle_unit import VehicleUnit


@pytest.mark.parametrize(
    ("size", "reduced"),
    [
        ((4000, 3000), (1200, 900)),
        ((4100, 3075), (1200, 900)),
        ((1200, 900), (1200, 900)),
        # Las mas pequenas no se amplian.
        ((1199, 899), (1199, 899)),
        ((400, 300), (400, 300)),
        ((4, 3), (4, 3)),
        # Casi exactas: se recorta lo que sobra, a lo ancho o a lo alto.
        ((4000, 2992), (1200, 900)),
        ((808, 600), (800, 600)),
        ((800, 606), (800, 600)),
    ],
)
def test_photo_is_reduced_to_the_expected_frame(
    size: tuple[int, int], reduced: tuple[int, int]
) -> None:
    """AC-015 y AC-116."""
    assert reduced_size(*size) == reduced


@pytest.mark.parametrize(
    "size", [(3000, 4000), (3000, 3000), (1920, 1080), (809, 600), (800, 607), (1, 1), (400, 0)]
)
def test_other_ratios_have_to_be_cropped(size: tuple[int, int]) -> None:
    """AC-216: ni en vertical, ni cuadrada, ni panoramica."""
    with pytest.raises(InvalidPhotoError) as refused:
        reduced_size(*size)

    assert refused.value.message == "Recorta la foto en proporción 4:3, en horizontal"


@pytest.mark.parametrize("size", [(4101, 3076), (3076, 4101), (65_535, 65_535)])
def test_huge_photo_is_refused_whatever_its_ratio(size: tuple[int, int]) -> None:
    """AC-216 y AC-220."""
    with pytest.raises(InvalidPhotoError) as refused:
        reduced_size(*size)

    message = "La foto es demasiado grande. Redúcela a 4.100 píxeles de lado como mucho"
    assert refused.value.message == message


def test_other_refusals_say_what_is_wrong() -> None:
    heavy = PhotoTooHeavyError()

    assert (heavy.message, heavy.code) == ("La foto supera el máximo de 1 MB", "file_too_large")
    assert heavy.details == {"max_upload_mb": 1}
    assert UnreadablePhotoError().message == "La foto debe ser un JPG que se pueda abrir"
    assert PhotoNotFoundError().message == "El coche no tiene foto"


def test_changing_the_photo_leaves_the_rest_of_the_car() -> None:
    """AC-017."""
    now = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
    car = VehicleUnit.create("taller", now, alias="Ibiza rojo", model_id="modelo")

    with_photo = car.with_photo("aa/bb/foto.jpg")

    assert (car.photo_path, with_photo.photo_path) == (None, "aa/bb/foto.jpg")
    assert with_photo.changed({"is_archived": True}, now).photo_path == "aa/bb/foto.jpg"
    assert with_photo.with_photo(None) == car
