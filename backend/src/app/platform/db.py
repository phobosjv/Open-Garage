"""Acceso a SQLite (ADR-0002).

PERS-R001: modo WAL, foreign_keys activadas y busy_timeout configurado.
PERS-R002: las transacciones son cortas. El worker nunca mantiene una abierta
mientras ejecuta OCR.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, override

from sqlalchemy import (
    Connection,
    DateTime,
    Dialect,
    Engine,
    MetaData,
    Select,
    Text,
    TypeDecorator,
    create_engine,
    event,
    func,
    select,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.shared.errors import DomainError
from app.shared.pagination import Page, PagedResult

BUSY_TIMEOUT_MS = 10_000

# SQLite solo puede modificar en una migracion las restricciones que tienen nombre.
NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
}

_WRITES = "app_writes"


class UtcDateTime(TypeDecorator[datetime]):
    """SQLite no guarda la zona horaria: se guarda en UTC y se devuelve indicandola."""

    impl = DateTime
    cache_ok = True

    @override
    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Fecha sin zona horaria")
        return value.astimezone(UTC).replace(tzinfo=None)

    @override
    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return None if value is None else value.replace(tzinfo=UTC)


# Asi ninguna tabla tiene que acordarse de guardar las fechas en UTC.
COLUMN_TYPES = {str: Text, datetime: UtcDateTime}


class Base(DeclarativeBase):
    """Raiz de los modelos ORM de todos los contextos."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = COLUMN_TYPES


def _configure_connection(dbapi_connection: Any, _record: Any) -> None:
    # sqlite3 abriria la transaccion tarde, con la primera escritura. La abre _begin.
    dbapi_connection.isolation_level = None
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
    cursor.execute("PRAGMA synchronous=NORMAL")
    # Sin esto, lo borrado sigue en el fichero y en las copias futuras (DATA-R014).
    cursor.execute("PRAGMA secure_delete=ON")
    cursor.close()


def _begin(connection: Connection) -> None:
    writes = connection.get_execution_options().get(_WRITES, False)
    # Fuera de unit_of_work nadie confirma los cambios: mejor un error que perderlos.
    connection.exec_driver_sql(f"PRAGMA query_only={'OFF' if writes else 'ON'}")
    connection.exec_driver_sql("BEGIN IMMEDIATE" if writes else "BEGIN")


def create_db_engine(database_url: str, storage_dir: Path | None = None) -> Engine:
    if storage_dir is not None:
        storage_dir.mkdir(parents=True, exist_ok=True)

    # hide_parameters: un error de SQL no debe llevar datos al registro (DATA-R002).
    engine = create_engine(database_url, echo=False, hide_parameters=True)
    event.listen(engine, "connect", _configure_connection)
    event.listen(engine, "begin", _begin)
    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


@contextmanager
def unit_of_work(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    """Transaccion corta. Fuera de este bloque no se escribe.

    Reserva la escritura al empezar, no al escribir. Si no, dos operaciones simultaneas
    leerian lo mismo y la segunda desharia lo que ha guardado la primera. Por eso no se
    puede anidar: la de dentro esperaria a la de fuera.
    """
    session = session_factory()
    try:
        session.connection(execution_options={_WRITES: True})
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def store_transaction[Store](
    open_session: Callable[[], AbstractContextManager[Session]],
    create_store: Callable[[Session], Store],
) -> Callable[[], AbstractContextManager[Store]]:
    """Los repositorios de un contexto dentro de una misma transaccion.

    De `open_session` depende que sirva para escribir o solo para leer.
    """

    @contextmanager
    def transaction() -> Iterator[Store]:
        with open_session() as session:
            yield create_store(session)

    return transaction


@contextmanager
def rejection_as(error: DomainError, reason: str) -> Iterator[None]:
    """La ultima palabra la tiene la base de datos: aqui solo se traduce su rechazo."""
    try:
        yield
    except IntegrityError as rejection:
        # SQLite solo dice que restriccion ha fallado en el texto del error.
        if str(rejection.orig) != reason:
            raise
        raise error from rejection


def fetch_page[Row, Entity](
    session: Session, query: Select[Row], page: Page, to_entity: Callable[[Row], Entity]
) -> PagedResult[Entity]:
    """El orden de `query` no puede tener empates: una fila saldria en dos paginas."""
    count = select(func.count()).select_from(query.order_by(None).subquery())
    rows = session.scalars(query.limit(page.limit).offset(page.offset))
    return PagedResult([to_entity(row) for row in rows], session.execute(count).scalar_one())
