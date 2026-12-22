"""Registro de las acciones de administracion (DATA-R009)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import text

from app.container import Container
from app.platform.audit import SqlAuditLog
from app.platform.db import unit_of_work
from app.shared.audit import AuditEntry

ENTRY = AuditEntry(
    action="account.password_reset",
    target_id="cuenta",
    actor_account_id="responsable",
    workshop_id="norte",
    occurred_at=datetime(2026, 12, 22, 10, 0, tzinfo=UTC),
)
FROM_THE_SERVER = AuditEntry("workshop.created", "sur", None, None, ENTRY.occurred_at)


def _entries(container: Container) -> list[tuple[object, ...]]:
    columns = "action, target_id, actor_account_id, workshop_id, occurred_at"
    with container.session_factory() as session:
        rows = session.execute(text(f"SELECT {columns} FROM audit_log ORDER BY action"))
        return [tuple(row) for row in rows]


def test_entry_keeps_who_did_what_and_when(container: Container) -> None:
    """AC-008."""
    with unit_of_work(container.session_factory) as session:
        SqlAuditLog(session).record(ENTRY)
        SqlAuditLog(session).record(FROM_THE_SERVER)

    at = "2026-12-22 10:00:00.000000"
    assert _entries(container) == [
        ("account.password_reset", "cuenta", "responsable", "norte", at),
        ("workshop.created", "sur", None, None, at),
    ]


def test_entry_disappears_if_the_action_fails(container: Container) -> None:
    """IDN-R013."""
    with pytest.raises(RuntimeError), unit_of_work(container.session_factory) as session:
        SqlAuditLog(session).record(ENTRY)
        raise RuntimeError("fallo simulado")

    assert _entries(container) == []
