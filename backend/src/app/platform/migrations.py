"""Migraciones automaticas al arrancar (FND-R002, FND-R003).

Se ejecuta como servicio propio de Docker Compose, antes que la API y el worker:

    python -m app.platform.migrations
"""

from __future__ import annotations

import logging
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, Engine

from app.config import Settings, get_settings
from app.platform.db import create_db_engine
from app.platform.logging import configure_logging, get_logger

ALEMBIC_DIR = Path(__file__).resolve().parents[3] / "alembic"
PRE_MIGRATION_DIR = "pre-migracion"
MAX_PRE_MIGRATION_COPIES = 5

# Alembic anuncia cada consulta de la revision, y la comprobacion de estado la hace
# cada pocos segundos.
logging.getLogger("alembic").setLevel(logging.WARNING)


def _alembic_config(database_url: str, script_dir: Path) -> Config:
    config = Config()
    # configparser interpreta el signo %, que es valido en una ruta.
    config.set_main_option("script_location", str(script_dir).replace("%", "%%"))
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    return config


def head_revision(script_dir: Path = ALEMBIC_DIR) -> str | None:
    return ScriptDirectory(str(script_dir)).get_current_head()


def current_revision(engine: Engine) -> str | None:
    with engine.connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


def can_have_model(connection: Connection, name: str | None, kind: str) -> bool:
    """SQLite crea varias tablas para cada indice de busqueda, y son solo suyas (ADR-0020)."""
    if kind != "table":
        return True
    query = "SELECT type FROM pragma_table_list WHERE schema = 'main' AND name = ?"
    return connection.exec_driver_sql(query, (name,)).scalar() not in ("virtual", "shadow")


def _copy_database(settings: Settings, revision: str | None, now: datetime) -> Path:
    """Copia coherente aunque haya cambios en el WAL. Conserva solo las ultimas."""
    target_dir = settings.backup_target_path / PRE_MIGRATION_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"{now:%Y%m%dT%H%M%S%f}Z_{revision or 'inicial'}.db"

    with (
        closing(sqlite3.connect(settings.database_path)) as source,
        closing(sqlite3.connect(target)) as copy,
    ):
        source.backup(copy)

    for old in sorted(target_dir.glob("*.db"))[:-MAX_PRE_MIGRATION_COPIES]:
        old.unlink()
    return target


def migrate(settings: Settings, script_dir: Path = ALEMBIC_DIR) -> Path | None:
    """Lleva la base de datos a la ultima revision. Devuelve la copia previa, si la hubo."""
    is_new = not settings.database_path.exists()
    engine = create_db_engine(settings.database_url, settings.database_path.parent)
    try:
        revision = current_revision(engine)
        if revision == head_revision(script_dir):
            return None
        copy = None if is_new else _copy_database(settings, revision, datetime.now(UTC))
        command.upgrade(_alembic_config(settings.database_url, script_dir), "head")
        return copy
    finally:
        engine.dispose()


def is_restoring(settings: Settings) -> bool:
    """Como la API: un disco de copias que falla no impide arrancar."""
    try:
        return settings.maintenance_flag.is_file()
    except OSError:
        return False


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    log = get_logger("migrations")
    if is_restoring(settings):
        # Una restauracion cortada: la base puede estar a medias, y `copias` la termina y la pone
        # al dia. Sin fallar, para que arranquen la API, el worker y `copias` (OPS-R009).
        log.warning("migration_skipped_restoring")
        return
    try:
        copy = migrate(settings)
    except Exception as error:
        log.exception("migration_failed")
        raise SystemExit(
            "La migracion ha fallado y la aplicacion no arrancara. Si habia datos, la copia "
            f"previa esta en la carpeta {PRE_MIGRATION_DIR} de las copias de seguridad."
        ) from error
    log.info("database_ready", pre_migration_copy=copy.name if copy else None)


if __name__ == "__main__":
    main()
