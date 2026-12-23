"""Documentos, sus vinculos, sus anotaciones y el tamano maximo (E5).

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-23 15:14:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_UNIT_OF_WORKSHOP = "uq_vehicle_unit_workshop_id_id"


def upgrade() -> None:
    # Un indice, y no una restriccion: asi no hay que rehacer la tabla de los coches.
    op.create_index(_UNIT_OF_WORKSHOP, "vehicle_unit", ["workshop_id", "id"], unique=True)
    _create_stored_file()
    _create_document()
    _create_document_indexes()
    _create_document_model()
    _create_document_vehicle()
    _create_annotation()
    _create_document_settings()


def _create_stored_file() -> None:
    op.create_table(
        "stored_file",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("relative_path", sa.Text(), nullable=False),
        sa.Column("format", sa.Text(), nullable=False),
        sa.Column("media_type", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "format IN ('pdf', 'jpg', 'png', 'webp', 'txt', 'docx', 'xlsx')",
            name=op.f("ck_stored_file_format"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stored_file")),
        sa.UniqueConstraint("content_hash", name=op.f("uq_stored_file_content_hash")),
        sa.UniqueConstraint("relative_path", name=op.f("uq_stored_file_relative_path")),
    )


def _create_document() -> None:
    op.create_table(
        "document",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("workshop_id", sa.Text(), nullable=False),
        sa.Column("file_id", sa.Text(), nullable=False),
        sa.Column("original_name", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("category_id", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_shared", sa.Boolean(), nullable=False),
        sa.Column("is_trashed", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "NOT (is_shared AND is_trashed)", name=op.f("ck_document_shared_or_trashed")
        ),
        sa.CheckConstraint(
            "kind IN ('manual', 'diagram', 'parts', 'guide', 'datasheet', 'bulletin', "
            "'invoice', 'photo', 'other')",
            name=op.f("ck_document_kind"),
        ),
        sa.ForeignKeyConstraint(
            ["workshop_id"], ["workshop.id"], name=op.f("fk_document_workshop_id_workshop")
        ),
        sa.ForeignKeyConstraint(
            ["file_id"], ["stored_file.id"], name=op.f("fk_document_file_id_stored_file")
        ),
        sa.ForeignKeyConstraint(
            ["category_id"], ["category.id"], name=op.f("fk_document_category_id_category")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document")),
        sa.UniqueConstraint("workshop_id", "file_id", name=op.f("uq_document_workshop_id")),
    )


def _create_document_indexes() -> None:
    op.create_index(op.f("ix_document_file_id"), "document", ["file_id"])
    op.create_index(op.f("ix_document_category_id"), "document", ["category_id"])
    op.create_index(
        "uq_document_shared_file",
        "document",
        ["file_id"],
        unique=True,
        sqlite_where=sa.text("is_shared"),
    )


def _create_document_model() -> None:
    op.create_table(
        "document_model",
        sa.Column("document_id", sa.Text(), nullable=False),
        sa.Column("model_id", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["document.id"],
            name=op.f("fk_document_model_document_id_document"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["model_id"],
            ["vehicle_model.id"],
            name=op.f("fk_document_model_model_id_vehicle_model"),
        ),
        sa.PrimaryKeyConstraint("document_id", "model_id", name=op.f("pk_document_model")),
    )
    op.create_index(op.f("ix_document_model_model_id"), "document_model", ["model_id"])


def _create_document_vehicle() -> None:
    op.create_table(
        "document_vehicle",
        sa.Column("document_id", sa.Text(), nullable=False),
        sa.Column("vehicle_id", sa.Text(), nullable=False),
        sa.Column("workshop_id", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["document.id"],
            name=op.f("fk_document_vehicle_document_id_document"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workshop_id", "vehicle_id"],
            ["vehicle_unit.workshop_id", "vehicle_unit.id"],
            name=op.f("fk_document_vehicle_workshop_id_vehicle_unit"),
        ),
        sa.PrimaryKeyConstraint("document_id", "vehicle_id", name=op.f("pk_document_vehicle")),
    )
    op.create_index(op.f("ix_document_vehicle_vehicle_id"), "document_vehicle", ["vehicle_id"])


def _create_annotation() -> None:
    op.create_table(
        "annotation",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("document_id", sa.Text(), nullable=False),
        sa.Column("workshop_id", sa.Text(), nullable=False),
        sa.Column("author_id", sa.Text(), nullable=False),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["document.id"],
            name=op.f("fk_annotation_document_id_document"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workshop_id"], ["workshop.id"], name=op.f("fk_annotation_workshop_id_workshop")
        ),
        sa.ForeignKeyConstraint(
            ["author_id"], ["account.id"], name=op.f("fk_annotation_author_id_account")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_annotation")),
    )
    op.create_index(op.f("ix_annotation_document_id"), "annotation", ["document_id", "workshop_id"])


def _create_document_settings() -> None:
    op.create_table(
        "document_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("max_upload_mb", sa.Integer(), nullable=False),
        sa.CheckConstraint("id = 1", name=op.f("ck_document_settings_single_row")),
        sa.CheckConstraint(
            "max_upload_mb BETWEEN 1 AND 1024", name=op.f("ck_document_settings_max_upload_mb")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_settings")),
    )


def downgrade() -> None:
    for table in (
        "document_settings",
        "annotation",
        "document_vehicle",
        "document_model",
        "document",
        "stored_file",
    ):
        op.drop_table(table)
    op.drop_index(_UNIT_OF_WORKSHOP, "vehicle_unit")
