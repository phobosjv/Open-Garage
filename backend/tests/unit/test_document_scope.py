"""Para qué coches sirve un documento: todos, unas marcas, unos modelos o coches (DOC-R002)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.contexts.documents.domain.document import (
    MAX_BRANDS,
    Brand,
    CarsNotChosenError,
    Document,
    DocumentKind,
    FileFormat,
    GeneralWithLinksError,
    NewDocument,
    StoredFile,
)
from app.shared.errors import ValidationError

NOW = datetime(2026, 12, 26, tzinfo=UTC)
FILE = StoredFile(
    id="fichero",
    content_hash="cd" * 32,
    relative_path="cd/cd/inventado.pdf",
    format=FileFormat.PDF,
    media_type="application/pdf",
    size_bytes=1_000,
)
SUZUKI = Brand("Suzuki", "suzuki")
SEAT = Brand("SEAT", "seat")


def _new(**data: object) -> Document:
    values: dict[str, object] = {
        "original_name": "manual.pdf",
        "title": "Manual de usuario",
        "kind": DocumentKind.MANUAL,
        "category_id": "general",
        **data,
    }
    return Document.create("taller-a", FILE, NOW, **NewDocument(**values))  # type: ignore[typeddict-item]


@pytest.mark.parametrize(
    "data",
    [
        {"is_general": True},
        {"brands": [SUZUKI]},
        {"model_ids": ["swift"]},
        {"vehicle_ids": ["rojo"]},
    ],
    ids=["general", "brand", "model", "car"],
)
def test_upload_says_what_cars_it_is_for(data: dict[str, object]) -> None:
    """DOC-R002: cualquiera de las cuatro cosas vale."""
    _new(**data).ensure_says_what_for()


def test_upload_without_saying_what_cars_it_is_for_is_refused() -> None:
    """AC-219."""
    with pytest.raises(CarsNotChosenError) as refused:
        _new().ensure_says_what_for()

    assert refused.value.details == {"fields": ["is_general"]}


def test_a_document_can_be_left_with_nothing_afterwards() -> None:
    """AC-121: al corregirlo no se exige, como al eliminar su único coche."""
    general = _new(is_general=True)

    assert not general.changed({"is_general": False}).is_general


@pytest.mark.parametrize(
    "links",
    [{"brands": [SUZUKI]}, {"model_ids": ["swift"]}],
    ids=["brand", "model"],
)
def test_general_document_has_no_brands_or_models(links: dict[str, object]) -> None:
    """AC-018: ya sirve para todos."""
    with pytest.raises(GeneralWithLinksError) as refused:
        _new(is_general=True, **links)

    assert refused.value.details == {"fields": ["is_general"]}
    with pytest.raises(GeneralWithLinksError):
        _new(**links).changed({"is_general": True})


def test_general_document_can_have_cars() -> None:
    assert _new(is_general=True, vehicle_ids=["rojo"]).vehicle_ids == ("rojo",)


def test_brands_are_kept_once_and_in_alphabetical_order() -> None:
    """Sin contar mayúsculas ni tildes, que no cuentan para compararlas (VEH-R006)."""
    document = _new(brands=[SUZUKI, SEAT, Brand("SUZUKI", "suzuki")])

    assert document.brands == (SEAT, SUZUKI)


def test_a_document_has_at_most_twenty_brands() -> None:
    many = [Brand(f"Marca {each}", f"marca{each}") for each in range(MAX_BRANDS + 1)]

    with pytest.raises(ValidationError) as refused:
        _new(brands=many)

    assert refused.value.details == {"fields": ["brands"]}
    assert len(_new(brands=many[:MAX_BRANDS]).brands) == MAX_BRANDS
