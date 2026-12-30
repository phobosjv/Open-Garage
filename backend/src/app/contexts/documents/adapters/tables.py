"""Tablas de `documents`. El fichero no se guarda aqui, solo donde esta (PERS-R003)."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.platform.db import Base

_KINDS = (
    "kind IN ('manual', 'diagram', 'parts', 'guide', 'datasheet', 'bulletin', 'invoice', "
    "'photo', 'other')"
)
_ALL_OR_NOTHING = (
    "(origin IS NULL AND engine IS NULL AND engine_version IS NULL "
    "AND extracted_at IS NULL AND text = '') OR (origin IS NOT NULL "
    "AND engine IS NOT NULL AND engine_version IS NOT NULL AND extracted_at IS NOT NULL)"
)


class StoredFileRow(Base):
    """No lleva taller: dos talleres pueden usar el mismo sin saberlo (DOC-R008)."""

    __tablename__ = "stored_file"
    __table_args__ = (
        CheckConstraint(
            "format IN ('pdf', 'jpg', 'png', 'webp', 'txt', 'docx', 'xlsx')", name="format"
        ),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    content_hash: Mapped[str] = mapped_column(unique=True)
    relative_path: Mapped[str] = mapped_column(unique=True)
    format: Mapped[str]
    media_type: Mapped[str]
    size_bytes: Mapped[int]


class DocumentRow(Base):
    __tablename__ = "document"
    __table_args__ = (
        UniqueConstraint("workshop_id", "file_id"),
        # Entre los compartidos tampoco se repite ningun fichero.
        Index("uq_document_shared_file", "file_id", unique=True, sqlite_where=text("is_shared")),
        # Lo que necesita la clave ajena de su texto.
        Index("uq_document_workshop_id_id", "workshop_id", "id", unique=True),
        CheckConstraint("NOT (is_shared AND is_trashed)", name="shared_or_trashed"),
        CheckConstraint(_KINDS, name="kind"),
        CheckConstraint("expires_on >= issued_on", name="dates"),
        # Para avisar de lo que caduca en cada taller (DOC-R018).
        Index("ix_document_workshop_id_expires_on", "workshop_id", "expires_on"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    workshop_id: Mapped[str] = mapped_column(ForeignKey("workshop.id"))
    file_id: Mapped[str] = mapped_column(ForeignKey("stored_file.id"), index=True)
    original_name: Mapped[str]
    title: Mapped[str]
    kind: Mapped[str]
    category_id: Mapped[str] = mapped_column(ForeignKey("category.id"), index=True)
    description: Mapped[str | None]
    issued_on: Mapped[date | None]
    expires_on: Mapped[date | None]
    is_shared: Mapped[bool]
    is_trashed: Mapped[bool]
    # Con valor por defecto: la columna llego cuando ya habia documentos (DOC-R002).
    is_general: Mapped[bool] = mapped_column(server_default=false())
    created_at: Mapped[datetime]


class DocumentBrandRow(Base):
    """Sin clave ajena: una marca no es una tabla, sino un dato de cada modelo (DOC-R002)."""

    __tablename__ = "document_brand"

    document_id: Mapped[str] = mapped_column(
        ForeignKey("document.id", ondelete="CASCADE"), primary_key=True
    )
    # Como se compara (VEH-R006). `brand`, como estaba en la lista al elegirla.
    brand_key: Mapped[str] = mapped_column(primary_key=True, index=True)
    brand: Mapped[str]


class DocumentModelRow(Base):
    __tablename__ = "document_model"

    document_id: Mapped[str] = mapped_column(
        ForeignKey("document.id", ondelete="CASCADE"), primary_key=True
    )
    model_id: Mapped[str] = mapped_column(
        ForeignKey("vehicle_model.id"), primary_key=True, index=True
    )


class DocumentVehicleRow(Base):
    __tablename__ = "document_vehicle"
    # Con el taller: la base de datos no admite un coche de otro (WKS-R001).
    __table_args__ = (
        ForeignKeyConstraint(
            ["workshop_id", "vehicle_id"], ["vehicle_unit.workshop_id", "vehicle_unit.id"]
        ),
    )

    document_id: Mapped[str] = mapped_column(
        ForeignKey("document.id", ondelete="CASCADE"), primary_key=True
    )
    vehicle_id: Mapped[str] = mapped_column(primary_key=True, index=True)
    workshop_id: Mapped[str]


class AnnotationRow(Base):
    __tablename__ = "annotation"
    __table_args__ = (Index(None, "document_id", "workshop_id"),)

    id: Mapped[str] = mapped_column(primary_key=True)
    # Al eliminar el documento se van las de todos los talleres (DOC-R012).
    document_id: Mapped[str] = mapped_column(ForeignKey("document.id", ondelete="CASCADE"))
    workshop_id: Mapped[str] = mapped_column(ForeignKey("workshop.id"))
    author_id: Mapped[str] = mapped_column(ForeignKey("account.id"))
    page: Mapped[int | None]
    text: Mapped[str]
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime | None]


class DocumentChunkRow(Base):
    """El texto de una pagina. Sin origen, espera al OCR."""

    __tablename__ = "document_chunk"
    # Con el taller: la base de datos no admite un texto de otro (WKS-R001).
    __table_args__ = (
        ForeignKeyConstraint(
            ["workshop_id", "document_id"],
            ["document.workshop_id", "document.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("document_id", "position"),
        Index(
            "ix_document_chunk_unread",
            "document_id",
            "position",
            sqlite_where=text("origin IS NULL"),
        ),
        CheckConstraint("position >= 1", name="position"),
        CheckConstraint("origin IN ('native', 'ocr')", name="origin"),
        CheckConstraint(_ALL_OR_NOTHING, name="source"),
        Index("ix_document_chunk_unreadable", "document_id", sqlite_where=text("is_readable = 0")),
        CheckConstraint(
            "is_readable = 1 OR (origin IS NOT NULL AND text = '')", name="is_readable"
        ),
    )

    # Un numero, y no un UUID: lo necesita el indice de busqueda (E8).
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[str]
    workshop_id: Mapped[str]
    position: Mapped[int]
    text: Mapped[str]
    origin: Mapped[str | None]
    engine: Mapped[str | None]
    engine_version: Mapped[str | None]
    extracted_at: Mapped[datetime | None]
    # Falso si el OCR no ha podido con ella. Se puede volver a intentar (ING-R009).
    is_readable: Mapped[bool]


class DocumentPreparationRow(Base):
    """Lo que se ha sacado de un documento. Como va lo dicen sus trabajos."""

    __tablename__ = "document_preparation"

    document_id: Mapped[str] = mapped_column(
        ForeignKey("document.id", ondelete="CASCADE"), primary_key=True
    )
    has_text: Mapped[bool]
    # Solo por un limite. Si falta una pagina ilegible, lo dice ella.
    is_partial: Mapped[bool]
    has_pdf: Mapped[bool]


class DocumentSettingsRow(Base):
    """Una sola fila, o ninguna si nadie ha cambiado nada."""

    __tablename__ = "document_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="single_row"),
        CheckConstraint("max_upload_mb BETWEEN 1 AND 1024", name="max_upload_mb"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    max_upload_mb: Mapped[int]
