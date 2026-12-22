"""Modelos de vehiculo, comunes, y coches de cada taller (E4).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-22 19:50:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    _create_vehicle_model()
    _create_vehicle_unit()


def _create_vehicle_model() -> None:
    op.create_table(
        "vehicle_model",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("brand", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("year_from", sa.Integer(), nullable=False),
        sa.Column("year_to", sa.Integer(), nullable=True),
        sa.Column("fuel", sa.Text(), nullable=False),
        sa.Column("displacement_cc", sa.Integer(), nullable=True),
        sa.Column("power_cv", sa.Integer(), nullable=True),
        sa.Column("engine_code", sa.Text(), nullable=True),
        sa.Column("brand_key", sa.Text(), nullable=False),
        sa.Column("name_key", sa.Text(), nullable=False),
        sa.Column("engine_code_key", sa.Text(), nullable=True),
        sa.Column("identity_key", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('car', 'motorcycle', 'van')", name=op.f("ck_vehicle_model_kind")
        ),
        sa.CheckConstraint(
            "fuel IN ('petrol', 'diesel', 'hybrid', 'electric', 'other')",
            name=op.f("ck_vehicle_model_fuel"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vehicle_model")),
        sa.UniqueConstraint("identity_key", name=op.f("uq_vehicle_model_identity_key")),
    )
    op.create_index(op.f("ix_vehicle_model_brand_key"), "vehicle_model", ["brand_key"])


def _create_vehicle_unit() -> None:
    op.create_table(
        "vehicle_unit",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("workshop_id", sa.Text(), nullable=False),
        sa.Column("model_id", sa.Text(), nullable=False),
        sa.Column("alias", sa.Text(), nullable=False),
        sa.Column("plate", sa.Text(), nullable=True),
        sa.Column("vin", sa.Text(), nullable=True),
        sa.Column("year", sa.Integer(), nullable=True),
        sa.Column("mileage_km", sa.Integer(), nullable=True),
        sa.Column("color", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_archived", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["workshop_id"], ["workshop.id"], name=op.f("fk_vehicle_unit_workshop_id_workshop")
        ),
        sa.ForeignKeyConstraint(
            ["model_id"],
            ["vehicle_model.id"],
            name=op.f("fk_vehicle_unit_model_id_vehicle_model"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vehicle_unit")),
        sa.UniqueConstraint("workshop_id", "vin", name=op.f("uq_vehicle_unit_workshop_id")),
    )
    op.create_index(op.f("ix_vehicle_unit_model_id"), "vehicle_unit", ["model_id"])


def downgrade() -> None:
    op.drop_table("vehicle_unit")
    op.drop_table("vehicle_model")
