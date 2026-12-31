"""El nombre de la aplicacion y su logo, que se ven antes de entrar (E11, ADR-0026).

La instalacion empieza llamandose «Open Garage», sin logo.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-31 12:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# La de esta migracion, y no la de cuando se aplica: deshacerla y repetirla deja lo mismo. En UTC y
# sin la zona, como guarda las fechas la aplicacion.
_CREATED = datetime(2026, 12, 31, 12, 0)


def upgrade() -> None:
    installation = op.create_table(
        "installation",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("logo_path", sa.Text(), nullable=True),
        sa.Column("icon_path", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("id = 1", name=op.f("ck_installation_one_row")),
        sa.CheckConstraint(
            "(logo_path IS NULL) = (icon_path IS NULL)",
            name=op.f("ck_installation_logo_with_icon"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_installation")),
    )
    op.bulk_insert(installation, [{"id": 1, "name": "Open Garage", "updated_at": _CREATED}])


def downgrade() -> None:
    op.drop_table("installation")
