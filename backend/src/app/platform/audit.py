"""Tabla `audit_log` (DATA-R009).

Comparte la transaccion con la accion que anota: o se guardan las dos o ninguna.
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime

from sqlalchemy import insert
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.platform.db import Base
from app.shared.audit import AuditEntry
from app.shared.ids import new_id


class AuditLogRow(Base):
    __tablename__ = "audit_log"

    id: Mapped[str] = mapped_column(primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(index=True)
    actor_account_id: Mapped[str | None]
    workshop_id: Mapped[str | None]
    action: Mapped[str]
    target_id: Mapped[str]


class SqlAuditLog:
    def __init__(self, session: Session) -> None:
        self._session = session

    def record(self, entry: AuditEntry) -> None:
        self._session.execute(insert(AuditLogRow).values(id=new_id(), **asdict(entry)))
