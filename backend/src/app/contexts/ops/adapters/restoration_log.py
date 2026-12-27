"""`audit_log` de la base principal, para lo que anota `copias` (OPS-R014)."""

from __future__ import annotations

from sqlalchemy.orm import Session, sessionmaker

from app.platform.audit import SqlAuditLog
from app.platform.db import unit_of_work
from app.shared.audit import AuditEntry


class SqlInstallLog:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def record(self, entry: AuditEntry) -> None:
        with unit_of_work(self._session_factory) as session:
            SqlAuditLog(session).record(entry)
