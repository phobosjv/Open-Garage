"""Documentos de un taller: privados, compartidos o en la papelera (DOC-R001 a DOC-R014).

Un error nunca repite lo escrito, y lo que alguien escribe no sale al mostrar el objeto en un
registro (DATA-R002).
"""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from enum import StrEnum
from typing import NotRequired, TypedDict, Unpack

from app.contexts.documents.domain.dates import check_dates
from app.shared.errors import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from app.shared.ids import new_id
from app.shared.principal import Principal, Role
from app.shared.text import one_line, several_lines

MAX_TITLE_LENGTH = 150
MAX_DESCRIPTION_LENGTH = 2_000
MAX_FILE_NAME_LENGTH = 255
MAX_LINKS = 50
MAX_BRANDS = 20

_NOT_IN_A_FILE_NAME = re.compile(r'[\\/:*?"<>|\x00-\x1f\x7f]')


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

    @property
    def label(self) -> str:
        """Como se muestra. Al buscar, un documento tambien se encuentra por el."""
        return _KIND_LABELS[self]


_KIND_LABELS = {
    DocumentKind.MANUAL: "Manual",
    DocumentKind.DIAGRAM: "Esquema",
    DocumentKind.PARTS: "Despiece",
    DocumentKind.GUIDE: "Guía",
    DocumentKind.DATASHEET: "Ficha técnica",
    DocumentKind.BULLETIN: "Boletín",
    DocumentKind.INVOICE: "Factura",
    DocumentKind.PHOTO: "Foto",
    DocumentKind.OTHER: "Otro",
}


class FileFormat(StrEnum):
    PDF = "pdf"
    JPG = "jpg"
    PNG = "png"
    WEBP = "webp"
    TXT = "txt"
    DOCX = "docx"
    XLSX = "xlsx"

    @property
    def is_photo(self) -> bool:
        return self in (FileFormat.JPG, FileFormat.PNG, FileFormat.WEBP)

    @property
    def is_office(self) -> bool:
        """Un navegador no los muestra: se ven en su version en PDF (ADR-0018)."""
        return self in (FileFormat.DOCX, FileFormat.XLSX)

    @property
    def has_pages(self) -> bool:
        """Un TXT se guarda en trozos, pero nadie los ve."""
        return not self.is_photo and self is not FileFormat.TXT


class DocumentNotFoundError(NotFoundError):
    """El mismo aviso si no existe, si es de otro taller o si ya no se comparte (WKS-R004)."""

    def __init__(self) -> None:
        super().__init__("No se encontró el documento")


class PdfVersionNotFoundError(NotFoundError):
    """No es un Word ni un Excel, o todavia no se ha convertido."""

    def __init__(self) -> None:
        super().__init__("Este documento no tiene versión en PDF")


class InvalidFileError(ValidationError):
    """No se admite lo que hay dentro del fichero (DOC-R014)."""

    def __init__(self, message: str) -> None:
        super().__init__(message, {"fields": ["file"]})


class VehicleToLinkNotFoundError(NotFoundError):
    """El mismo aviso si no existe que si es de otro taller (WKS-R004)."""

    def __init__(self) -> None:
        super().__init__("No se encontró el coche")


class DocumentTakenError(ConflictError):
    """El taller ya tiene ese fichero, aunque se haya comprobado antes (DOC-R003)."""

    def __init__(self) -> None:
        super().__init__("Ya tienes ese documento", {"fields": ["file"]})


class AlreadySharedError(ConflictError):
    """Otro documento con el mismo fichero ya esta compartido."""

    def __init__(self, existing_id: str | None = None) -> None:
        details: dict[str, object] = {} if existing_id is None else {"existing_id": existing_id}
        super().__init__("Ese documento ya está compartido", details)


class RepeatedFileError(ConflictError):
    """Lo que se sube ya esta guardado, y se dice donde (DOC-R003).

    Solo con algo que el taller vea: de lo privado de otro no se avisa (DOC-R008).
    """

    def __init__(self, existing: Document, workshop_id: str) -> None:
        message = "Ya tienes ese documento"
        if not existing.belongs_to(workshop_id):
            message = "Ese documento ya está compartido"
        elif existing.is_trashed:
            message = "Ya tienes ese documento, pero está en la papelera"
        super().__init__(message, {"fields": ["file"], "existing_id": existing.id})


class ChosenCategoryNotFoundError(ValidationError):
    def __init__(self) -> None:
        super().__init__("La categoría elegida no existe", {"fields": ["category_id"]})


class ChosenModelNotFoundError(ValidationError):
    def __init__(self) -> None:
        super().__init__("El modelo elegido no existe", {"fields": ["model_ids"]})


class ChosenBrandNotFoundError(ValidationError):
    """Una marca sin ningun modelo no esta en la lista (VEH-R006)."""

    def __init__(self) -> None:
        super().__init__("La marca elegida no existe", {"fields": ["brands"]})


class CarsNotChosenError(ValidationError):
    """Al subirlo hay que decir para que coches sirve (DOC-R002)."""

    def __init__(self) -> None:
        super().__init__(
            "Elige para qué coches sirve: todos, unas marcas, unos modelos o unos coches",
            {"fields": ["is_general"]},
        )


class GeneralWithLinksError(ValidationError):
    def __init__(self) -> None:
        super().__init__(
            "Un documento general ya sirve para todos los coches. Quita las marcas y los modelos",
            {"fields": ["is_general"]},
        )


class ChosenVehicleNotFoundError(ValidationError):
    """El mismo aviso si no existe que si es de otro taller (WKS-R004)."""

    def __init__(self) -> None:
        super().__init__("El coche elegido no existe", {"fields": ["vehicle_ids"]})


@dataclass(frozen=True)
class Brand:
    """Como sale en la lista de `vehicles`, y su forma de compararla (VEH-R006)."""

    name: str
    key: str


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
    issued_on: NotRequired[date | None]
    expires_on: NotRequired[date | None]
    is_general: NotRequired[bool]
    brands: NotRequired[Collection[Brand]]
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
    issued_on: date | None
    expires_on: date | None
    is_general: bool
    brands: Collection[Brand]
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


def _valid_brands(brands: Collection[Brand]) -> tuple[Brand, ...]:
    """Una vez cada una, la primera, por orden alfabetico sin contar mayusculas ni tildes."""
    first: dict[str, Brand] = {}
    for brand in brands:
        first.setdefault(brand.key, brand)
    unique = sorted(first.values(), key=lambda brand: brand.key)
    if len(unique) > MAX_BRANDS:
        raise ValidationError(
            f"Un documento no puede ser de más de {MAX_BRANDS} marcas", {"fields": ["brands"]}
        )
    return tuple(unique)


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
    # La suya y cuando caduca o toca la siguiente (DOC-R017).
    issued_on: date | None = None
    expires_on: date | None = None
    # Sale en todos los coches. Sin marcas ni modelos: ya sirve para todos (DOC-R002).
    is_general: bool = False
    brands: Collection[Brand] = ()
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

    @property
    def file_name(self) -> str:
        """Para descargarlo. Sin los signos que algun sistema no admite en un nombre."""
        return self._name_as(self.file.format)

    @property
    def pdf_name(self) -> str:
        return self._name_as(FileFormat.PDF)

    def belongs_to(self, workshop_id: str) -> bool:
        return self.workshop_id == workshop_id

    def ensure_belongs_to(self, workshop_id: str) -> None:
        """Uno ajeno solo se alcanza si esta compartido: no se revela nada con decir que no."""
        if not self.belongs_to(workshop_id):
            raise PermissionDeniedError

    def ensure_changeable_by(self, actor: Principal, changes: DocumentChanges) -> None:
        """El `admin` corrige los datos de uno ajeno, pero no lo manda a la papelera (DOC-R011)."""
        if actor.role is not Role.ADMIN or "is_trashed" in changes:
            self.ensure_belongs_to(actor.workshop_id)

    def ensure_says_what_for(self) -> None:
        """Al subirlo (DOC-R002). Despues se puede quedar sin nada, al eliminar su coche."""
        if not (self.is_general or self.brands or self.model_ids or self.vehicle_ids):
            raise CarsNotChosenError

    def ensure_accepts_vehicle(self, vehicle_id: str) -> None:
        """Cada taller tiene su propio limite: solo cuentan sus coches."""
        _valid_links([*self.vehicle_ids, vehicle_id], "vehicle_id", "coches")

    def changed(self, changes: DocumentChanges) -> Document:
        """Tambien lo envia a la papelera y lo recupera (DOC-R012)."""
        changed = replace(self, **changes)
        if changed.is_shared and changed.is_trashed:
            raise ConflictError("Deja de compartirlo antes de borrarlo", {"fields": ["is_trashed"]})
        # Si solo llega una fecha y no cuadra con la otra, la que esta mal es la que llega.
        only_issued = "issued_on" in changes and "expires_on" not in changes
        return changed._checked("issued_on" if only_issued else "expires_on")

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

    def _name_as(self, file_format: FileFormat) -> str:
        name = " ".join(_NOT_IN_A_FILE_NAME.sub(" ", self.title).split())
        return f"{name}.{file_format}"

    def _checked(self, blamed_date: str = "expires_on") -> Document:
        check_dates(self.issued_on, self.expires_on, blamed_date)
        brands = _valid_brands(self.brands)
        model_ids = _valid_links(self.model_ids, "model_ids", "modelos")
        if self.is_general and (brands or model_ids):
            raise GeneralWithLinksError
        return replace(
            self,
            title=one_line(self.title, "title", "El título", MAX_TITLE_LENGTH),
            description=None if self.description is None else _valid_description(self.description),
            brands=brands,
            model_ids=model_ids,
            vehicle_ids=_valid_links(self.vehicle_ids, "vehicle_ids", "coches"),
        )
