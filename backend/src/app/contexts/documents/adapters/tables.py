"""Tablas de `documents`. El fichero no se guarda aqui, solo donde esta (PERS-R003)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.platform.db import Base

_KINDS = (
    "kind IN ('manual', 'diagram', 'parts', 'guide', 'datasheet', 'bulletin', 'invoice', "
    "'photo', 'other')"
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
        CheckConstraint("NOT (is_shared AND is_trashed)", name="shared_or_trashed"),
        CheckConstraint(_KINDS, name="kind"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    workshop_id: Mapped[str] = mapped_column(ForeignKey("workshop.id"))
    file_id: Mapped[str] = mapped_column(ForeignKey("stored_file.id"), index=True)
    original_name: Mapped[str]
    title: Mapped[str]
    kind: Mapped[str]
    category_id: Mapped[str] = mapped_column(ForeignKey("category.id"), index=True)
    description: Mapped[str | None]
    is_shared: Mapped[bool]
    is_trashed: Mapped[bool]
    created_at: Mapped[datetime]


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


class DocumentSettingsRow(Base):
    """Una sola fila, o ninguna si nadie ha cambiado nada."""

    __tablename__ = "document_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="single_row"),
        CheckConstraint("max_upload_mb BETWEEN 1 AND 1024", name="max_upload_mb"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    max_upload_mb: Mapped[int]
