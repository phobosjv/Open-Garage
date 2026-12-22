"""Acceso a SQLite (ADR-0002).

PERS-R001: modo WAL, foreign_keys activadas y busy_timeout configurado.
PERS-R002: las transacciones son cortas. El worker nunca mantiene una abierta
mientras ejecuta OCR.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, MetaData, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

BUSY_TIMEOUT_MS = 10_000

# SQLite solo puede modificar en una migracion las restricciones que tienen nombre.
NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
}


class Base(DeclarativeBase):
    """Raiz de los modelos ORM de todos los contextos."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def _configure_connection(dbapi_connection: Any, _record: Any) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()


def create_db_engine(database_url: str, storage_dir: Path | None = None) -> Engine:
    if storage_dir is not None:
        storage_dir.mkdir(parents=True, exist_ok=True)

    # hide_parameters: un error de SQL no debe llevar datos al registro (DATA-R002).
    engine = create_engine(database_url, echo=False, hide_parameters=True)
    event.listen(engine, "connect", _configure_connection)
    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


@contextmanager
def unit_of_work(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    """Transaccion corta. Fuera de este bloque no se escribe."""
    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
