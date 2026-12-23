"""Documentos: datos validos, estados y privacidad (DOC-R001 a DOC-R014)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.contexts.documents.domain.document import (
    Document,
    DocumentChanges,
    DocumentKind,
    FileFormat,
    StoredFile,
)
from app.contexts.documents.domain.settings import DocumentSettings
from app.shared.errors import ConflictError, ValidationError

NOW = datetime(2026, 12, 23, tzinfo=UTC)
FILE = StoredFile(
    id="fichero",
    content_hash="ab" * 32,
    relative_path="ab/ab/inventado.pdf",
    format=FileFormat.PDF,
    media_type="application/pdf",
    size_bytes=1_000,
)
BRAKES = Document.create(
    "taller-a",
    FILE,
    NOW,
    original_name="frenos_v2.pdf",
    title="Manual de frenos",
    kind=DocumentKind.MANUAL,
    category_id="frenos",
    description="Incluye el ABS",
    model_ids=["ibiza"],
    vehicle_ids=["rojo"],
)

BAD_TITLE = "El título debe tener entre 1 y 150 caracteres, con alguna letra o número"
BAD_DESCRIPTION = "La descripción no puede pasar de 2000 caracteres"


def _named(original_name: str) -> str:
    return Document.create(
        "taller-a",
        FILE,
        NOW,
        original_name=original_name,
        title="Manual",
        kind=DocumentKind.MANUAL,
        category_id="frenos",
    ).original_name


def test_new_document_is_private_and_has_no_links() -> None:
    """AC-001 (DOC-R005)."""
    document = Document.create(
        "taller-a",
        FILE,
        NOW,
        original_name="a.pdf",
        title="Manual",
        kind=DocumentKind.OTHER,
        category_id="frenos",
    )

    assert document == Document(
        id=document.id,
        workshop_id="taller-a",
        file=FILE,
        original_name="a.pdf",
        title="Manual",
        kind=DocumentKind.OTHER,
        category_id="frenos",
        description=None,
        model_ids=(),
        vehicle_ids=(),
        is_shared=False,
        is_trashed=False,
        created_at=NOW,
    )


def test_texts_are_tidied() -> None:
    """AC-002."""
    changed = BRAKES.changed({"title": "  Frenos   ABS ", "description": " Uno\n\n  dos \n"})

    assert (changed.title, changed.description) == ("Frenos ABS", "Uno\n\n  dos")
    assert BRAKES.changed({"description": " \n "}).description is None


@pytest.mark.parametrize(
    "changes",
    [
        {"title": "t" * 150},
        {"title": "7"},
        {"description": "d" * 2_000},
        {"description": None},
        {"model_ids": tuple(f"{number:02}" for number in range(50))},
        {"model_ids": ()},
    ],
)
def test_values_at_the_limit_are_valid(changes: DocumentChanges) -> None:
    changed = BRAKES.changed(changes)

    assert {field: getattr(changed, field) for field in changes} == changes


@pytest.mark.parametrize(
    ("changes", "message", "field"),
    [
        ({"title": " "}, BAD_TITLE, "title"),
        ({"title": "¡...!"}, BAD_TITLE, "title"),
        ({"title": "t" * 151}, BAD_TITLE, "title"),
        ({"description": "d" * 2_001}, BAD_DESCRIPTION, "description"),
        (
            {"model_ids": [str(number) for number in range(51)]},
            "Un documento no se puede vincular a más de 50 modelos",
            "model_ids",
        ),
    ],
)
def test_invalid_values_are_rejected(changes: DocumentChanges, message: str, field: str) -> None:
    """AC-207. El mensaje no repite lo escrito."""
    with pytest.raises(ValidationError) as rejected:
        BRAKES.changed(changes)

    assert (rejected.value.message, rejected.value.details) == (message, {"fields": [field]})


def test_new_document_is_checked_too() -> None:
    """AC-207: tambien los coches, que solo se indican al subirlo."""
    with pytest.raises(ValidationError) as rejected:
        Document.create(
            "taller-a",
            FILE,
            NOW,
            original_name="a.pdf",
            title="Manual",
            kind=DocumentKind.MANUAL,
            category_id="frenos",
            vehicle_ids=[str(number) for number in range(51)],
        )

    assert rejected.value.message == "Un documento no se puede vincular a más de 50 coches"
    assert rejected.value.details == {"fields": ["vehicle_ids"]}


def test_repeated_links_count_once() -> None:
    """AC-116: y el orden en que se eligen no cuenta."""
    assert BRAKES.changed({"model_ids": ["leon", "ibiza", "leon"]}) == BRAKES.changed(
        {"model_ids": ["ibiza", "leon"]}
    )


@pytest.mark.parametrize(
    ("sent", "kept"),
    [
        ("frenos v2.pdf", "frenos v2.pdf"),
        ("../../etc/passwd", "passwd"),
        ("C:\\Fotos\\señal ñ.jpg", "señal ñ.jpg"),
        ("a\r\nb\x00\u202e.pdf", "ab.pdf"),
        ("n" * 300 + ".pdf", "n" * 255),
        ("carpeta/", "sin nombre"),
        ("", "sin nombre"),
    ],
)
def test_original_name_is_only_a_name(sent: str, kept: str) -> None:
    """AC-114."""
    assert _named(sent) == kept


def test_change_leaves_the_rest_as_it_was() -> None:
    """AC-006 y AC-110."""
    changed = BRAKES.changed({"kind": DocumentKind.DIAGRAM, "category_id": "electricidad"})

    assert (changed.file, changed.vehicle_ids, changed.created_at) == (FILE, ("rojo",), NOW)
    assert changed.changed({"kind": DocumentKind.MANUAL, "category_id": "frenos"}) == BRAKES
    assert BRAKES.changed({}) == BRAKES


def test_sharing_changes_nothing_else() -> None:
    """AC-008 y AC-009 (DOC-R010)."""
    shared = BRAKES.shared()

    assert (BRAKES.is_shared, shared.is_shared) == (False, True)
    assert shared.shared() == shared
    assert shared.unshared() == BRAKES == BRAKES.unshared()


def test_trash_keeps_everything() -> None:
    """AC-010 (DOC-R012)."""
    trashed = BRAKES.changed({"is_trashed": True})

    assert trashed.is_trashed
    assert trashed.changed({"is_trashed": False}) == BRAKES


def test_steps_cannot_be_skipped() -> None:
    """AC-211 (DOC-R012)."""
    trashed = BRAKES.changed({"is_trashed": True})
    trashed.ensure_deletable()

    with pytest.raises(ConflictError, match="Deja de compartirlo antes de borrarlo") as rejected:
        BRAKES.shared().changed({"is_trashed": True})
    assert rejected.value.details == {"fields": ["is_trashed"]}
    with pytest.raises(ConflictError, match="Envía el documento a la papelera antes"):
        BRAKES.ensure_deletable()
    with pytest.raises(ConflictError, match="Recupera el documento antes de compartirlo"):
        trashed.shared()


def test_private_data_is_not_shown_in_a_log() -> None:
    """AC-216."""
    shown = repr(BRAKES)

    assert BRAKES.id in shown
    assert not [text for text in ("Manual de", "ABS", "frenos_v2") if text in shown]


@pytest.mark.parametrize("megabytes", [1, 1_024])
def test_upload_limit_at_the_edge_is_valid(megabytes: int) -> None:
    assert DocumentSettings(megabytes).max_upload_mb == megabytes


@pytest.mark.parametrize("megabytes", [0, -1, 1_025])
def test_impossible_upload_limit_is_rejected(megabytes: int) -> None:
    """DOC-R009."""
    with pytest.raises(ValidationError) as rejected:
        DocumentSettings(megabytes)

    assert rejected.value.message == "El tamaño máximo debe estar entre 1 y 1024 MB"
    assert rejected.value.details == {"fields": ["max_upload_mb"]}
