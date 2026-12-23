"""SQLite real y temporal (TEST-R004): PERS-R001 y transacciones."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta, timezone

import pytest
from sqlalchemy import Column, MetaData, Table, insert, select, text
from sqlalchemy.exc import OperationalError, StatementError
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.platform.db import BUSY_TIMEOUT_MS, UtcDateTime, unit_of_work

MOMENT = Table("moment", MetaData(), Column("at", UtcDateTime))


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
    assert pragma("secure_delete") == 1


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


def test_date_is_stored_in_utc_and_read_with_its_timezone(
    session_factory: sessionmaker[Session],
) -> None:
    in_madrid = datetime(2026, 12, 22, 0, 30, 0, 123456, tzinfo=timezone(timedelta(hours=1)))

    with unit_of_work(session_factory) as session:
        MOMENT.create(session.connection())
        session.execute(insert(MOMENT).values(at=in_madrid))
        stored = session.execute(text("SELECT at FROM moment")).scalar_one()
        read = session.execute(select(MOMENT.c.at)).scalar_one()

    assert stored == "2026-12-21 23:30:00.123456"
    assert (read, read.tzinfo) == (in_madrid, UTC)


def test_date_without_timezone_is_rejected(session_factory: sessionmaker[Session]) -> None:
    with (
        pytest.raises(StatementError, match="Fecha sin zona horaria"),
        unit_of_work(session_factory) as session,
    ):
        MOMENT.create(session.connection())
        session.execute(insert(MOMENT).values(at=datetime(2026, 12, 22, 10, 0)))


@pytest.mark.usefixtures("sample_table")
def test_writing_outside_a_unit_of_work_is_rejected(session_factory: sessionmaker[Session]) -> None:
    """Nadie confirmaria el cambio: sin este error, se perderia sin avisar."""
    with pytest.raises(OperationalError, match="readonly"), session_factory() as session:
        session.execute(text("INSERT INTO sample (id) VALUES (1)"))
