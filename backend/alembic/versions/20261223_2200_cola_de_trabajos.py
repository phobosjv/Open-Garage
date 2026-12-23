"""Cola de trabajos, con un trabajo por cada documento que ya hubiera (E6).

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-23 22:00:00+00:00
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PREPARE = "document.prepare"
_BULK = 1


def upgrade() -> None:
    job = op.create_table(
        "job",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("document_id", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("due_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint(
            "state IN ('pending', 'running', 'done', 'failed')", name=op.f("ck_job_state")
        ),
        sa.CheckConstraint("attempts BETWEEN 0 AND 4", name=op.f("ck_job_attempts")),
        sa.CheckConstraint(
            "state <> 'failed' OR reason IS NOT NULL", name=op.f("ck_job_failed_reason")
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["document.id"],
            name=op.f("fk_job_document_id_document"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_job")),
        sa.UniqueConstraint("document_id", "kind", name=op.f("uq_job_document_id")),
    )
    op.create_index(
        "uq_job_running", "job", ["state"], unique=True, sqlite_where=sa.text("state = 'running'")
    )
    op.create_index("ix_job_queue", "job", ["state", "priority", "due_at"])
    _enqueue_existing_documents(job)


def _enqueue_existing_documents(job: sa.Table) -> None:
    """Por antiguedad: primero los que llevan mas tiempo guardados."""
    document = sa.table("document", sa.column("id", sa.Text), sa.column("created_at", sa.DateTime))
    now = datetime.now(UTC).replace(tzinfo=None)
    jobs = [
        {
            "id": str(uuid.uuid4()),
            "document_id": document_id,
            "kind": _PREPARE,
            "state": "pending",
            "priority": _BULK,
            "attempts": 0,
            "due_at": uploaded_at,
            "created_at": now,
        }
        for document_id, uploaded_at in op.get_bind().execute(sa.select(document))
    ]
    op.bulk_insert(job, jobs)


def downgrade() -> None:
    op.drop_table("job")
