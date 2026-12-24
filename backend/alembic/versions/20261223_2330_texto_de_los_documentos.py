"""El texto de cada documento, pagina a pagina (E7).

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-23 23:30:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DOCUMENT_OF_WORKSHOP = "uq_document_workshop_id_id"


def upgrade() -> None:
    # Un indice, y no una restriccion: asi no hay que rehacer la tabla de los documentos.
    op.create_index(_DOCUMENT_OF_WORKSHOP, "document", ["workshop_id", "id"], unique=True)
    _create_document_chunk()
    _index_what_is_left_to_read()
    op.create_table(
        "document_preparation",
        sa.Column("document_id", sa.Text(), nullable=False),
        sa.Column("has_text", sa.Boolean(), nullable=False),
        sa.Column("is_partial", sa.Boolean(), nullable=False),
        sa.Column("has_pdf", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["document.id"],
            name=op.f("fk_document_preparation_document_id_document"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("document_id", name=op.f("pk_document_preparation")),
    )


def _create_document_chunk() -> None:
    op.create_table(
        "document_chunk",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Text(), nullable=False),
        sa.Column("workshop_id", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("origin", sa.Text(), nullable=True),
        sa.Column("engine", sa.Text(), nullable=True),
        sa.Column("engine_version", sa.Text(), nullable=True),
        sa.Column("extracted_at", sa.DateTime(), nullable=True),
        sa.Column("is_readable", sa.Boolean(), nullable=False),
        sa.CheckConstraint("position >= 1", name=op.f("ck_document_chunk_position")),
        sa.CheckConstraint("origin IN ('native', 'ocr')", name=op.f("ck_document_chunk_origin")),
        sa.CheckConstraint(
            "(origin IS NULL AND engine IS NULL AND engine_version IS NULL "
            "AND extracted_at IS NULL AND text = '') OR (origin IS NOT NULL "
            "AND engine IS NOT NULL AND engine_version IS NOT NULL AND extracted_at IS NOT NULL)",
            name=op.f("ck_document_chunk_source"),
        ),
        sa.CheckConstraint(
            "is_readable = 1 OR (origin IS NOT NULL AND text = '')",
            name=op.f("ck_document_chunk_is_readable"),
        ),
        sa.ForeignKeyConstraint(
            ["workshop_id", "document_id"],
            ["document.workshop_id", "document.id"],
            name=op.f("fk_document_chunk_workshop_id_document"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_chunk")),
        sa.UniqueConstraint("document_id", "position", name=op.f("uq_document_chunk_document_id")),
    )


def _index_what_is_left_to_read() -> None:
    op.create_index(
        "ix_document_chunk_unread",
        "document_chunk",
        ["document_id", "position"],
        sqlite_where=sa.text("origin IS NULL"),
    )
    op.create_index(
        "ix_document_chunk_unreadable",
        "document_chunk",
        ["document_id"],
        sqlite_where=sa.text("is_readable = 0"),
    )


def downgrade() -> None:
    op.drop_table("document_preparation")
    op.drop_table("document_chunk")
    op.drop_index(_DOCUMENT_OF_WORKSHOP, table_name="document")
