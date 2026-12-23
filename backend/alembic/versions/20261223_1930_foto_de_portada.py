"""La foto de portada de cada coche (E4).

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-23 19:30:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ONE_PHOTO_ONE_CAR = "uq_vehicle_unit_photo_path"


def upgrade() -> None:
    op.add_column("vehicle_unit", sa.Column("photo_path", sa.Text(), nullable=True))
    # Un indice, y no una restriccion: asi no hay que rehacer la tabla de los coches.
    op.create_index(_ONE_PHOTO_ONE_CAR, "vehicle_unit", ["photo_path"], unique=True)


def downgrade() -> None:
    op.drop_index(_ONE_PHOTO_ONE_CAR, "vehicle_unit")
    op.drop_column("vehicle_unit", "photo_path")
