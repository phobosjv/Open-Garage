"""Donde late cada servicio (SYS-R003, ADR-0028).

El worker, en la base principal, que es la que usa. `copias`, en su `estado.db`: asi late tambien
mientras restaura, cuando la base principal se esta cambiando.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.contexts.ops.adapters.state_db import SqliteOpsState
from app.contexts.ops.adapters.tables import ServiceHeartbeatRow
from app.contexts.ops.domain.backup import BackupFailedError
from app.contexts.ops.domain.system import Service
from app.platform.db import unit_of_work
from app.shared.errors import ServiceUnavailableError

_UNAVAILABLE = "No se puede leer ni escribir donde late el servicio"


@contextmanager
def _unavailable() -> Iterator[None]:
    """La base ocupada o el disco que falta: no se sabe, y quien mira lo dice."""
    try:
        yield
    except (SQLAlchemyError, BackupFailedError, sqlite3.Error, OSError) as error:
        raise ServiceUnavailableError(_UNAVAILABLE) from error


class SqlHeartbeats:
    """`service_heartbeat`, en la base principal (migracion 0015)."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def beat(self, service: Service, at: datetime) -> None:
        row = sqlite_insert(ServiceHeartbeatRow).values(service=service.value, beat_at=at)
        upsert = row.on_conflict_do_update(index_elements=["service"], set_={"beat_at": at})
        with _unavailable(), unit_of_work(self._session_factory) as session:
            session.execute(upsert)

    def last_beat(self, service: Service) -> datetime | None:
        query = select(ServiceHeartbeatRow.beat_at).where(
            ServiceHeartbeatRow.service == service.value
        )
        with _unavailable(), self._session_factory() as session:
            return session.scalar(query)


class StateHeartbeats:
    """`heartbeat`, en `estado.db`, junto a las copias (OPS-R011)."""

    def __init__(self, target: Path) -> None:
        self._state = SqliteOpsState(target)

    def beat(self, service: Service, at: datetime) -> None:
        with _unavailable():
            self._state.beat(service.value, at)

    def last_beat(self, service: Service) -> datetime | None:
        with _unavailable():
            return self._state.last_beat(service.value)
