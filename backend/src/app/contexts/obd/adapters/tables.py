"""Tablas de `obd`: el catalogo, comun, y las notas, privadas de cada taller (ADR-0030).

Las listas y los conjuntos de textos van en JSON dentro de columnas TEXT (obd_contracts.md).
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.platform.db import Base

_SYSTEMS = "system IN ('powertrain', 'chassis', 'body', 'network')"
_ORIGINS = "origin IN ('obdex', 'manufacturer_list', 'obdb', 'admin')"


class TroubleCodeRow(Base):
    __tablename__ = "trouble_code"
    # No hay dos con el mismo codigo y la misma marca, escrita de cualquier forma (OBD-R002).
    __table_args__ = (
        UniqueConstraint("code", "brand_key"),
        CheckConstraint(_SYSTEMS, name="system"),
        CheckConstraint(_ORIGINS, name="origin"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    code: Mapped[str]
    brand: Mapped[str | None]
    brand_key: Mapped[str]
    system: Mapped[str]
    title: Mapped[str]
    title_en: Mapped[str | None]
    description: Mapped[str | None]
    description_en: Mapped[str | None]
    causes: Mapped[str]
    symptoms: Mapped[str]
    search_key: Mapped[str]
    origin: Mapped[str]
    translated: Mapped[str]
    edited: Mapped[str]
    edited_at: Mapped[datetime | None]
    catalog_version: Mapped[str | None]


class TroubleCodeNoteRow(Base):
    """Sin clave ajena al codigo: la nota sobrevive a que se borre (OBD-R006)."""

    __tablename__ = "trouble_code_note"
    __table_args__ = (Index(None, "workshop_id", "code", "brand_key"),)

    id: Mapped[str] = mapped_column(primary_key=True)
    workshop_id: Mapped[str] = mapped_column(ForeignKey("workshop.id"))
    code: Mapped[str]
    brand_key: Mapped[str]
    author_id: Mapped[str] = mapped_column(ForeignKey("account.id"))
    text: Mapped[str]
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime | None]
