"""Tabla de `customers`, privada de cada taller (ADR-0012, ADR-0013)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.platform.db import Base


class CustomerRow(Base):
    __tablename__ = "customer"
    # Un coche apunta a las dos columnas: asi no puede ser de un cliente de otro taller (CUS-R003).
    __table_args__ = (UniqueConstraint("workshop_id", "id"),)

    id: Mapped[str] = mapped_column(primary_key=True)
    workshop_id: Mapped[str] = mapped_column(ForeignKey("workshop.id"))
    name: Mapped[str]
    name_key: Mapped[str]
    phone: Mapped[str | None]
    notes: Mapped[str | None]
    created_at: Mapped[datetime]
