"""Donde late cada servicio: la base principal y `estado.db` pasan la misma suite (TEST-R005).

SYS-R003, AC-102, AC-201 y AC-203, y la migracion 0015.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from app.config import Settings
from app.container import Container
from app.contexts.ops.adapters.heartbeats import SqlHeartbeats, StateHeartbeats
from app.contexts.ops.adapters.state_db import SCHEMA_VERSION, STATE_NAME, SqliteOpsState
from app.contexts.ops.domain.system import Service
from app.contexts.ops.ports.system import Heartbeats
from app.platform.db import create_db_engine, create_session_factory
from app.platform.migrations import ALEMBIC_DIR, migrate
from app.shared.errors import ServiceUnavailableError

BEAT = datetime(2026, 12, 31, 15, 1, 0, 123456, tzinfo=UTC)


@pytest.fixture(params=["main_database", "state_db"])
def heartbeats(request: pytest.FixtureRequest, container: Container) -> Heartbeats:
    if request.param == "main_database":
        return SqlHeartbeats(container.session_factory)
    target = container.settings.backup_target_path
    target.mkdir(parents=True)
    return StateHeartbeats(target)


# --- La suite de los dos


def test_a_service_that_never_beat_has_no_beat(heartbeats: Heartbeats) -> None:
    """AC-102."""
    assert heartbeats.last_beat(Service.WORKER) is None


def test_the_last_beat_is_kept_as_it_was(heartbeats: Heartbeats) -> None:
    heartbeats.beat(Service.WORKER, BEAT)

    found = heartbeats.last_beat(Service.WORKER)

    assert found == BEAT
    assert found is not None and found.tzinfo is not None


def test_a_new_beat_replaces_the_one_before(heartbeats: Heartbeats) -> None:
    later = BEAT + timedelta(minutes=1)
    heartbeats.beat(Service.WORKER, BEAT)

    heartbeats.beat(Service.WORKER, later)

    assert heartbeats.last_beat(Service.WORKER) == later


def test_each_service_has_its_own(heartbeats: Heartbeats) -> None:
    heartbeats.beat(Service.COPIAS, BEAT)

    assert heartbeats.last_beat(Service.WORKER) is None
    assert heartbeats.last_beat(Service.COPIAS) == BEAT


# --- `estado.db`


def test_without_the_backups_disk_it_cannot_be_read_and_nothing_is_created(
    tmp_path: Path,
) -> None:
    """AC-201: `copias` sale como que no se sabe."""
    target = tmp_path / "copias"

    with pytest.raises(ServiceUnavailableError):
        StateHeartbeats(target).last_beat(Service.COPIAS)

    assert not target.exists()


def test_without_state_db_copias_never_started_and_it_is_not_created(tmp_path: Path) -> None:
    assert StateHeartbeats(tmp_path).last_beat(Service.COPIAS) is None

    assert not (tmp_path / STATE_NAME).exists()


def test_a_state_db_of_the_version_before_gets_somewhere_to_beat(tmp_path: Path) -> None:
    SqliteOpsState(tmp_path).destination()
    with closing(sqlite3.connect(tmp_path / STATE_NAME)) as connection:
        connection.executescript("DROP TABLE heartbeat; PRAGMA user_version = 5;")

    StateHeartbeats(tmp_path).beat(Service.COPIAS, BEAT)

    assert StateHeartbeats(tmp_path).last_beat(Service.COPIAS) == BEAT
    with closing(sqlite3.connect(tmp_path / STATE_NAME)) as connection:
        assert connection.execute("PRAGMA user_version").fetchone() == (SCHEMA_VERSION,)


def test_a_beat_that_cannot_be_written_says_so(tmp_path: Path) -> None:
    """AC-203: quien late lo anota y sigue. Aqui, la carpeta de las copias es un fichero."""
    target = tmp_path / "copias"
    target.write_bytes(b"no es una carpeta")

    with pytest.raises(ServiceUnavailableError):
        StateHeartbeats(target).beat(Service.COPIAS, BEAT)


# --- La base principal


@pytest.fixture
def unmigrated(settings: Settings) -> Iterator[SqlHeartbeats]:
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_db_engine(settings.database_url, settings.database_path.parent)
    yield SqlHeartbeats(create_session_factory(engine))
    engine.dispose()


def test_a_database_without_the_table_cannot_be_read_nor_written(
    unmigrated: SqlHeartbeats,
) -> None:
    """Por ejemplo, a medias de una restauracion: el worker sale como que no se sabe."""
    with pytest.raises(ServiceUnavailableError):
        unmigrated.last_beat(Service.WORKER)
    with pytest.raises(ServiceUnavailableError):
        unmigrated.beat(Service.WORKER, BEAT)


def test_the_migration_starts_empty_and_can_be_undone(settings: Settings) -> None:
    """Hasta que late, el worker no ha arrancado nunca."""
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    config.set_main_option("sqlalchemy.url", settings.database_url)
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    command.upgrade(config, "0014")
    structure = "SELECT name, sql FROM sqlite_master ORDER BY 1"
    with closing(sqlite3.connect(settings.database_path)) as db:
        before = db.execute(structure).fetchall()

    migrate(settings)
    with closing(sqlite3.connect(settings.database_path)) as db:
        assert db.execute("SELECT * FROM service_heartbeat").fetchall() == []
    command.downgrade(config, "0014")

    with closing(sqlite3.connect(settings.database_path)) as db:
        assert db.execute(structure).fetchall() == before
