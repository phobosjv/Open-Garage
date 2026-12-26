"""Para qué coches sirve un documento: todos, unas marcas, unos modelos o coches (DOC-R002).

Hasta ahora era general todo lo que no tenía modelo ni coche. Los que ya había así se quedan como
generales, que es lo que eran para su taller. Los que solo tenían coches dejan de serlo.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-26 18:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Sin modelo ni coche de su propio taller: los de otros talleres no los veía quien lo subió.
_ALREADY_GENERAL = (
    "UPDATE document SET is_general = 1 "
    "WHERE NOT EXISTS (SELECT 1 FROM document_model AS link WHERE link.document_id = document.id) "
    "AND NOT EXISTS (SELECT 1 FROM document_vehicle AS link "
    "WHERE link.document_id = document.id AND link.workshop_id = document.workshop_id)"
)


def upgrade() -> None:
    # Sin reconstruir la tabla: perdería los disparadores del índice de búsqueda (ADR-0020).
    op.add_column(
        "document",
        sa.Column("is_general", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "document_brand",
        sa.Column("document_id", sa.Text(), nullable=False),
        sa.Column("brand_key", sa.Text(), nullable=False),
        sa.Column("brand", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["document.id"],
            name=op.f("fk_document_brand_document_id_document"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("document_id", "brand_key", name=op.f("pk_document_brand")),
    )
    op.create_index(op.f("ix_document_brand_brand_key"), "document_brand", ["brand_key"])
    op.execute(_ALREADY_GENERAL)


def downgrade() -> None:
    op.drop_index(op.f("ix_document_brand_brand_key"), "document_brand")
    op.drop_table("document_brand")
    op.drop_column("document", "is_general")
