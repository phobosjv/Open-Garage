"""Entorno de Alembic. La URL se toma de la configuracion de la aplicacion."""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

import app.container  # noqa: F401 - registra en Base las tablas de todos los contextos
from app.config import get_settings
from app.platform.db import Base
from app.platform.migrations import can_have_model

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# Al arrancar, app.platform.migrations ya indica la base de datos. Desde la linea de
# comandos se toma de la configuracion de la aplicacion.
if not config.get_main_option("sqlalchemy.url"):
    settings = get_settings()
    # SQLite crea el fichero, pero no la carpeta que lo contiene.
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        # Si no, sqlite3 guarda cada CREATE TABLE en el momento.
        connect_args={"autocommit": False},
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,  # SQLite necesita batch mode para ALTER TABLE
            include_name=lambda name, kind, _parents: can_have_model(connection, name, kind),
            # Todo o nada: una actualizacion cortada a la mitad se puede repetir.
            transactional_ddl=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
