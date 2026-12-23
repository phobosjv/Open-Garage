"""Los ficheros de los documentos en un disco real (ADR-0003). Todo es inventado (TEST-R006)."""

from __future__ import annotations

import hashlib
import io
from dataclasses import replace
from pathlib import Path

import pytest
from PIL import Image

from app.config import Settings
from app.container import Container
from app.contexts.documents.domain.document import FileFormat
from app.contexts.documents.ports.files import DocumentFiles
from app.shared.errors import ValidationError

OFFICE = "application/vnd.openxmlformats-officedocument"


@pytest.fixture
def files(container: Container) -> DocumentFiles:
    return container.document_files


def _on_disk(settings: Settings) -> list[Path]:
    return [path for path in settings.storage_root.rglob("*") if path.is_file()]


def test_file_is_kept_as_it_was_sent(files: DocumentFiles, settings: Settings) -> None:
    """AC-003 y AC-114: el nombre sale del contenido, y la ruta es relativa (DATA-R003)."""
    content = b"%PDF-1.4 inventado"
    content_hash = hashlib.sha256(content).hexdigest()

    stored = files.save(io.BytesIO(content), FileFormat.PDF)

    folder = f"{content_hash[:2]}/{content_hash[2:4]}"
    assert stored.relative_path == f"{folder}/{content_hash}-{stored.id}.pdf"
    assert (stored.content_hash, stored.size_bytes) == (content_hash, len(content))
    assert (stored.format, stored.media_type) == (FileFormat.PDF, "application/pdf")
    assert files.locate(stored).read_bytes() == content
    assert _on_disk(settings) == [settings.storage_root.resolve() / stored.relative_path]


@pytest.mark.parametrize(
    ("file_format", "content", "media_type"),
    [
        (FileFormat.JPG, b"x", "image/jpeg"),
        (FileFormat.PNG, b"x", "image/png"),
        (FileFormat.WEBP, b"x", "image/webp"),
        (FileFormat.DOCX, b"x", f"{OFFICE}.wordprocessingml.document"),
        (FileFormat.XLSX, b"x", f"{OFFICE}.spreadsheetml.sheet"),
        (FileFormat.TXT, "señal".encode(), "text/plain; charset=utf-8"),
        (FileFormat.TXT, "señal".encode("cp1252"), "text/plain; charset=windows-1252"),
    ],
)
def test_every_format_has_its_media_type(
    files: DocumentFiles, file_format: FileFormat, content: bytes, media_type: str
) -> None:
    """AC-004 y AC-112."""
    stored = files.save(io.BytesIO(content), file_format)

    assert stored.media_type == media_type
    assert stored.relative_path.endswith(f".{file_format}")
    assert files.locate(stored).read_bytes() == content


def test_same_content_twice_is_kept_in_two_files(files: DocumentFiles, settings: Settings) -> None:
    """AC-106: borrar uno no puede llevarse el que otra persona esta subiendo."""
    first, second = (files.save(io.BytesIO(b"igual"), FileFormat.PDF) for _ in range(2))
    assert first.content_hash == second.content_hash
    assert len(_on_disk(settings)) == 2

    files.delete(first)
    files.delete(first)

    assert _on_disk(settings) == [files.locate(second)]


def test_content_goes_from_identifying_to_saving(files: DocumentFiles) -> None:
    """Cada paso lo lee desde el principio, aunque el anterior lo haya dejado a medias."""
    upload = io.BytesIO("Par de apriete en señal".encode())

    stored = files.save(upload, files.identify(upload, "notas.txt"))

    assert files.locate(stored).read_bytes() == upload.getvalue()
    assert stored.content_hash == hashlib.sha256(upload.getvalue()).hexdigest()


def test_shared_photo_leaves_the_original_untouched(files: DocumentFiles) -> None:
    """AC-113."""
    exif = Image.Exif()
    exif[0x010F] = "MOVIL-INVENTADO"
    photo = io.BytesIO()
    Image.new("RGB", (8, 8), "red").save(photo, "JPEG", exif=exif)
    stored = files.save(photo, FileFormat.JPG)

    clean = files.without_metadata(stored)

    assert b"MOVIL-INVENTADO" not in clean
    assert files.locate(stored).read_bytes() == photo.getvalue()


def test_path_from_the_database_cannot_leave_the_store(files: DocumentFiles) -> None:
    """SEC-R008: aunque alguien la hubiera cambiado."""
    stored = replace(files.save(io.BytesIO(b"x"), FileFormat.PDF), relative_path="../../fuera.pdf")

    for operation in (files.locate, files.delete):
        with pytest.raises(ValidationError):
            operation(stored)


def test_free_space_is_known(files: DocumentFiles) -> None:
    assert files.free_bytes() > 0
