"""Documentos de un taller: privados, compartidos o en la papelera (DOC-R001 a DOC-R014).

Un error nunca repite lo escrito, y lo que alguien escribe no sale al mostrar el objeto en un
registro (DATA-R002).
"""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from typing import NotRequired, TypedDict, Unpack

from app.shared.errors import ConflictError, NotFoundError, ValidationError
from app.shared.ids import new_id
from app.shared.text import one_line, several_lines

MAX_TITLE_LENGTH = 150
MAX_DESCRIPTION_LENGTH = 2_000
MAX_FILE_NAME_LENGTH = 255
MAX_LINKS = 50


class DocumentKind(StrEnum):
    """Que es el documento. De que trata lo dice su categoria."""

    MANUAL = "manual"
    DIAGRAM = "diagram"
    PARTS = "parts"
    GUIDE = "guide"
    DATASHEET = "datasheet"
    BULLETIN = "bulletin"
    INVOICE = "invoice"
    PHOTO = "photo"
    OTHER = "other"


class FileFormat(StrEnum):
    PDF = "pdf"
    JPG = "jpg"
    PNG = "png"
    WEBP = "webp"
    TXT = "txt"
    DOCX = "docx"
    XLSX = "xlsx"


class DocumentNotFoundError(NotFoundError):
    """El mismo aviso si no existe, si es de otro taller o si ya no se comparte (WKS-R004)."""

    def __init__(self) -> None:
        super().__init__("No se encontró el documento")


class InvalidFileError(ValidationError):
    """No se admite lo que hay dentro del fichero (DOC-R014)."""

    def __init__(self, message: str) -> None:
        super().__init__(message, {"fields": ["file"]})


class VehicleToLinkNotFoundError(NotFoundError):
    """El mismo aviso si no existe que si es de otro taller (WKS-R004)."""

    def __init__(self) -> None:
        super().__init__("No se encontró el coche")


class DocumentTakenError(ConflictError):
    """El taller ya tiene ese fichero (DOC-R003)."""

    def __init__(self) -> None:
        super().__init__("Ya tienes ese documento", {"fields": ["file"]})


class AlreadySharedError(ConflictError):
    """Otro documento con el mismo fichero ya esta compartido."""

    def __init__(self) -> None:
        super().__init__("Ese documento ya está compartido")


class ChosenCategoryNotFoundError(ValidationError):
    def __init__(self) -> None:
        super().__init__("La categoría elegida no existe", {"fields": ["category_id"]})


class ChosenModelNotFoundError(ValidationError):
    def __init__(self) -> None:
        super().__init__("El modelo elegido no existe", {"fields": ["model_ids"]})


class ChosenVehicleNotFoundError(ValidationError):
    """El mismo aviso si no existe que si es de otro taller (WKS-R004)."""

    def __init__(self) -> None:
        super().__init__("El coche elegido no existe", {"fields": ["vehicle_ids"]})


@dataclass(frozen=True, kw_only=True)
class StoredFile:
    """Lo que hay en el disco. Lo pueden usar varios documentos (DOC-R008)."""

    id: str
    content_hash: str
    relative_path: str
    format: FileFormat
    media_type: str
    size_bytes: int


class NewDocument(TypedDict):
    original_name: str
    title: str
    kind: DocumentKind
    category_id: str
    description: NotRequired[str | None]
    model_ids: NotRequired[Collection[str]]
    vehicle_ids: NotRequired[Collection[str]]


class DocumentChanges(TypedDict, total=False):
    """Lo que no esta no cambia. Ni el taller ni el fichero se pueden cambiar.

    Los coches tampoco van aqui: cada taller vincula los suyos.
    """

    title: str
    kind: DocumentKind
    category_id: str
    description: str | None
    model_ids: Collection[str]
    is_trashed: bool


def _valid_description(text: str) -> str | None:
    return several_lines(text, "description", "La descripción no puede", MAX_DESCRIPTION_LENGTH)


def _only_the_name(text: str) -> str:
    """Solo se muestra. Nunca se usa para guardar ni para buscar el fichero (SEC-R008)."""
    name = re.split(r"[\\/]", text)[-1]
    printable = "".join(char for char in name if char.isprintable()).strip()
    return printable[:MAX_FILE_NAME_LENGTH] or "sin nombre"


def _valid_links(ids: Collection[str], field: str, label: str) -> tuple[str, ...]:
    """En un orden fijo: el que se eligio no significa nada."""
    links = tuple(sorted(set(ids)))
    if len(links) > MAX_LINKS:
        raise ValidationError(
            f"Un documento no se puede vincular a más de {MAX_LINKS} {label}", {"fields": [field]}
        )
    return links


@dataclass(frozen=True, kw_only=True)
class Document:
    id: str
    workshop_id: str
    file: StoredFile
    original_name: str = field(repr=False)
    title: str = field(repr=False)
    kind: DocumentKind
    category_id: str
    description: str | None = field(default=None, repr=False)
    model_ids: Collection[str] = ()
    # Solo los del taller que pregunta. En uno compartido no son los de su dueno.
    vehicle_ids: Collection[str] = ()
    is_shared: bool = False
    is_trashed: bool = False
    created_at: datetime

    @classmethod
    def create(
        cls, workshop_id: str, file: StoredFile, now: datetime, **data: Unpack[NewDocument]
    ) -> Document:
        """Siempre privado: compartirlo es otra accion (DOC-R005)."""
        document = cls(id=new_id(), workshop_id=workshop_id, file=file, created_at=now, **data)
        name = _only_the_name(document.original_name)
        return replace(document, original_name=name)._checked()

    def changed(self, changes: DocumentChanges) -> Document:
        """Tambien lo envia a la papelera y lo recupera (DOC-R012)."""
        changed = replace(self, **changes)
        if changed.is_shared and changed.is_trashed:
            raise ConflictError("Deja de compartirlo antes de borrarlo", {"fields": ["is_trashed"]})
        return changed._checked()

    def shared(self) -> Document:
        if self.is_trashed:
            raise ConflictError("Recupera el documento antes de compartirlo")
        return replace(self, is_shared=True)

    def unshared(self) -> Document:
        return replace(self, is_shared=False)

    def ensure_deletable(self) -> None:
        """Dos pasos para perder un documento: borrarlo y eliminarlo (DOC-R012)."""
        if not self.is_trashed:
            raise ConflictError("Envía el documento a la papelera antes de eliminarlo")

    def _checked(self) -> Document:
        return replace(
            self,
            title=one_line(self.title, "title", "El título", MAX_TITLE_LENGTH),
            description=None if self.description is None else _valid_description(self.description),
            model_ids=_valid_links(self.model_ids, "model_ids", "modelos"),
            vehicle_ids=_valid_links(self.vehicle_ids, "vehicle_ids", "coches"),
        )
