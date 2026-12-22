"""SQLite real y temporal (TEST-R004): PERS-R001 y transacciones."""

from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.platform.db import BUSY_TIMEOUT_MS, unit_of_work


def _count(session_factory: sessionmaker[Session]) -> int:
    with session_factory() as session:
        return int(session.execute(text("SELECT count(*) FROM sample")).scalar_one())


@pytest.fixture
def sample_table(session_factory: sessionmaker[Session]) -> None:
    with unit_of_work(session_factory) as session:
        session.execute(text("CREATE TABLE sample (id INTEGER PRIMARY KEY)"))


def test_connection_applies_required_pragmas(db_session: Session) -> None:
    def pragma(name: str) -> object:
        return db_session.execute(text(f"PRAGMA {name}")).scalar_one()

    assert pragma("journal_mode") == "wal"
    assert pragma("foreign_keys") == 1
    assert pragma("busy_timeout") == BUSY_TIMEOUT_MS


@pytest.mark.usefixtures("sample_table")
def test_unit_of_work_commits_on_success(session_factory: sessionmaker[Session]) -> None:
    with unit_of_work(session_factory) as session:
        session.execute(text("INSERT INTO sample (id) VALUES (1)"))

    assert _count(session_factory) == 1


@pytest.mark.usefixtures("sample_table")
def test_unit_of_work_rolls_back_on_error(session_factory: sessionmaker[Session]) -> None:
    with pytest.raises(RuntimeError), unit_of_work(session_factory) as session:
        session.execute(text("INSERT INTO sample (id) VALUES (1)"))
        raise RuntimeError("fallo simulado")

    assert _count(session_factory) == 0
