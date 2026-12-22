"""SQLite real y temporal (TEST-R004): PERS-R001 y transacciones."""

from __future__ import annotations

import sqlite3
from contextlib import closing

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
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


def test_unit_of_work_reserves_the_write_before_reading(
    settings: Settings, session_factory: sessionmaker[Session]
) -> None:
    """Si esperase a escribir, dos operaciones simultaneas leerian lo mismo."""
    with (
        unit_of_work(session_factory),
        closing(sqlite3.connect(settings.database_path, timeout=0)) as other,
        pytest.raises(sqlite3.OperationalError, match="locked"),
    ):
        other.execute("BEGIN IMMEDIATE")


@pytest.mark.usefixtures("sample_table")
def test_reading_does_not_wait_for_a_writer(session_factory: sessionmaker[Session]) -> None:
    with unit_of_work(session_factory) as writer:
        writer.execute(text("INSERT INTO sample (id) VALUES (1)"))

        assert _count(session_factory) == 0


@pytest.mark.usefixtures("sample_table")
def test_reading_session_does_not_see_later_changes(
    db_session: Session, session_factory: sessionmaker[Session]
) -> None:
    """El total y las filas de una pagina salen de la misma vista de los datos."""
    count = text("SELECT count(*) FROM sample")
    before = db_session.execute(count).scalar_one()

    with unit_of_work(session_factory) as writer:
        writer.execute(text("INSERT INTO sample (id) VALUES (1)"))

    assert db_session.execute(count).scalar_one() == before
