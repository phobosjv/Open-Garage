"""Tabla de la cola (ADR-0004).

No lleva taller (WKS-R001): solo identificadores y fechas, y ninguna ruta los devuelve. El
taller es el de su documento.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.platform.db import Base


class JobRow(Base):
    __tablename__ = "job"
    __table_args__ = (
        UniqueConstraint("document_id", "kind"),
        # Nunca dos en curso, aunque el codigo fallara (JOB-R002).
        Index("uq_job_running", "state", unique=True, sqlite_where=text("state = 'running'")),
        Index("ix_job_queue", "state", "priority", "due_at"),
        CheckConstraint("state IN ('pending', 'running', 'done', 'failed')", name="state"),
        CheckConstraint("attempts BETWEEN 0 AND 4", name="attempts"),
        CheckConstraint("state <> 'failed' OR reason IS NOT NULL", name="failed_reason"),
    )

    id: Mapped[str] = mapped_column(primary_key=True)
    # Un trabajo desaparece con su documento (JOB-R008).
    document_id: Mapped[str] = mapped_column(ForeignKey("document.id", ondelete="CASCADE"))
    kind: Mapped[str]
    state: Mapped[str]
    priority: Mapped[int]
    attempts: Mapped[int]
    reason: Mapped[str | None]
    due_at: Mapped[datetime]
    created_at: Mapped[datetime]
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
