"""Tabla de `taxonomy`. No lleva taller: el arbol es comun a todos (TAX-R003)."""

from __future__ import annotations

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.platform.db import Base


class CategoryRow(Base):
    __tablename__ = "category"

    id: Mapped[str] = mapped_column(primary_key=True)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("category.id"), index=True)
    name: Mapped[str]
    slug: Mapped[str]
    path: Mapped[str] = mapped_column(unique=True)
    is_system: Mapped[bool]
