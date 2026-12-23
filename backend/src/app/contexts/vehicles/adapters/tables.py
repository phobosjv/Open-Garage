"""Tablas de `vehicles`. Los modelos son comunes; los coches, de cada taller (ADR-0012)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.platform.db import Base


class VehicleModelRow(Base):
    __tablename__ = "vehicle_model"
    __table_args__ = (
        CheckConstraint("kind IN ('car', 'motorcycle', 'van')", name="kind"),
        CheckConstraint("fuel IN ('petrol', 'diesel', 'hybrid', 'electric', 'other')", name="fuel"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    kind: Mapped[str]
    brand: Mapped[str]
    name: Mapped[str]
    year_from: Mapped[int]
    year_to: Mapped[int | None]
    fuel: Mapped[str]
    displacement_cc: Mapped[int | None]
    power_cv: Mapped[int | None]
    engine_code: Mapped[str | None]
    brand_key: Mapped[str] = mapped_column(index=True)
    name_key: Mapped[str]
    engine_code_key: Mapped[str | None]
    identity_key: Mapped[str] = mapped_column(unique=True)


class VehicleUnitRow(Base):
    __tablename__ = "vehicle_unit"
    # Tambien sirve de indice por taller. Para SQLite, dos coches sin VIN no chocan.
    __table_args__ = (
        UniqueConstraint("workshop_id", "vin"),
        # Un documento apunta a las dos columnas: asi no puede ser de un coche de otro taller.
        Index("uq_vehicle_unit_workshop_id_id", "workshop_id", "id", unique=True),
        Index("uq_vehicle_unit_photo_path", "photo_path", unique=True),
        # Con el taller: la base de datos no admite un cliente de otro (CUS-R003).
        ForeignKeyConstraint(
            ["workshop_id", "customer_id"], ["customer.workshop_id", "customer.id"]
        ),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    workshop_id: Mapped[str] = mapped_column(ForeignKey("workshop.id"))
    model_id: Mapped[str] = mapped_column(ForeignKey("vehicle_model.id"), index=True)
    alias: Mapped[str]
    plate: Mapped[str | None]
    vin: Mapped[str | None]
    year: Mapped[int | None]
    mileage_km: Mapped[int | None]
    color: Mapped[str | None]
    notes: Mapped[str | None]
    customer_id: Mapped[str | None] = mapped_column(index=True)
    photo_path: Mapped[str | None]
    is_archived: Mapped[bool]
    created_at: Mapped[datetime]
