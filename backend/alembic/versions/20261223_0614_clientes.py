"""Clientes de cada taller, y el cliente de cada coche (E18).

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-23 06:14:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CUSTOMER_OF_CAR = "fk_vehicle_unit_workshop_id_customer"
_CARS_BY_CUSTOMER = "ix_vehicle_unit_customer_id"


def upgrade() -> None:
    op.create_table(
        "customer",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("workshop_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("name_key", sa.Text(), nullable=False),
        sa.Column("phone", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["workshop_id"], ["workshop.id"], name=op.f("fk_customer_workshop_id_workshop")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customer")),
        sa.UniqueConstraint("workshop_id", "id", name=op.f("uq_customer_workshop_id")),
    )
    with op.batch_alter_table("vehicle_unit") as cars:
        cars.add_column(sa.Column("customer_id", sa.Text(), nullable=True))
        cars.create_foreign_key(
            op.f(_CUSTOMER_OF_CAR),
            "customer",
            ["workshop_id", "customer_id"],
            ["workshop_id", "id"],
        )
        cars.create_index(op.f(_CARS_BY_CUSTOMER), ["customer_id"])


def downgrade() -> None:
    with op.batch_alter_table("vehicle_unit") as cars:
        cars.drop_index(op.f(_CARS_BY_CUSTOMER))
        cars.drop_constraint(op.f(_CUSTOMER_OF_CAR), type_="foreignkey")
        cars.drop_column("customer_id")
    op.drop_table("customer")
