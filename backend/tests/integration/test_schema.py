"""Las migraciones crean lo que esperan los modelos, y la base de datos lo hace cumplir."""

from __future__ import annotations

import sqlite3
from contextlib import closing

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.config import Settings
from app.container import Container
from app.platform.db import Base, unit_of_work
from app.platform.migrations import ALEMBIC_DIR, can_have_model

NEW_WORKSHOP = (
    "INSERT INTO workshop VALUES ('norte', 'Taller Norte', 1, '2026-12-22 10:00:00.000000')"
)
NEW_ACCOUNT = (
    "INSERT INTO account VALUES "
    "('una', '{workshop}', 'lola', 'hash', '{role}', 1, NULL, '2026-12-22 10:00:00.000000')"
)


def test_migrations_create_what_the_models_expect(container: Container) -> None:
    """PERS-R004: un modelo cambiado sin su migracion se descubre aqui."""
    with container.engine.connect() as connection:
        # Todo menos las tablas que SQLite crea para los indices de busqueda (ADR-0020).
        ours = {"include_name": lambda name, kind, _: can_have_model(connection, name, kind)}
        context = MigrationContext.configure(connection, opts=ours)
        differences = compare_metadata(context, Base.metadata)

    assert differences == []


def test_identity_migration_can_be_undone(settings: Settings) -> None:
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    config.set_main_option("sqlalchemy.url", settings.database_url)
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)

    command.upgrade(config, "0002")
    command.downgrade(config, "0001")

    with closing(sqlite3.connect(settings.database_path)) as db:
        assert db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall() == [
            ("alembic_version",)
        ]


@pytest.mark.parametrize(
    ("workshop", "role", "constraint"),
    [("norte", "jefe", "ck_account_role"), ("no-existe", "user", "FOREIGN KEY")],
    ids=["unknown_role", "unknown_workshop"],
)
def test_database_rejects_an_impossible_account(
    container: Container, workshop: str, role: str, constraint: str
) -> None:
    """Toda cuenta tiene un taller y un rol, tambien si se escribe por otra via."""
    with (
        pytest.raises(IntegrityError, match=constraint),
        unit_of_work(container.session_factory) as session,
    ):
        session.execute(text(NEW_WORKSHOP))
        session.execute(text(NEW_ACCOUNT.format(workshop=workshop, role=role)))
