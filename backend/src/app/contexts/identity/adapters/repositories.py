"""Repositorios de `identity` sobre SQLite. Devuelven entidades de dominio (ARCH-R007).

Las columnas se llaman como los atributos de cada entidad: `asdict` basta para guardarla, y
anadir un atributo sin su migracion falla en vez de perder el dato.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import asdict
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.dialects import sqlite
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession

from app.contexts.identity.adapters.tables import (
    AccountRow,
    LoginAttemptRow,
    SessionRow,
    WorkshopRow,
)
from app.contexts.identity.domain.account import Account, AccountNotFoundError
from app.contexts.identity.domain.login_attempts import LoginAttempts
from app.contexts.identity.domain.session import Session
from app.contexts.identity.domain.workshop import Workshop
from app.contexts.identity.ports.repositories import (
    AccountRepository,
    ActiveSession,
    IdentityStore,
    IdentityTransaction,
    LoginAttemptsRepository,
    SessionRepository,
    WorkshopRepository,
)
from app.platform.audit import SqlAuditLog
from app.platform.db import fetch_page
from app.shared.audit import AuditLog
from app.shared.errors import ConflictError, NotFoundError
from app.shared.pagination import Page, PagedResult
from app.shared.principal import Role


@contextmanager
def _unique(column: str, message: str) -> Iterator[None]:
    """El indice unico decide si un nombre esta ocupado: aqui solo se traduce su rechazo."""
    try:
        yield
    except IntegrityError as error:
        # SQLite solo dice que restriccion ha fallado en el texto del error.
        if str(error.orig) != f"UNIQUE constraint failed: {column}":
            raise
        raise ConflictError(message, {"fields": [column.rpartition(".")[2]]}) from error


def _unique_workshop_name() -> AbstractContextManager[None]:
    return _unique("workshop.name", "Ya hay un taller con ese nombre")


def _unique_username() -> AbstractContextManager[None]:
    # No dice en que taller esta ni si sigue activa (AC-206).
    return _unique("account.username", "Ese nombre de usuario no está disponible")


def _to_workshop(row: WorkshopRow) -> Workshop:
    return Workshop(id=row.id, name=row.name, created_at=row.created_at, is_active=row.is_active)


def _to_account(row: AccountRow) -> Account:
    return Account(
        id=row.id,
        workshop_id=row.workshop_id,
        username=row.username,
        role=Role(row.role),
        created_at=row.created_at,
        password_hash=row.password_hash,
        temporary_password_expires_at=row.temporary_password_expires_at,
        is_active=row.is_active,
    )


def _to_session(row: SessionRow) -> Session:
    return Session(
        account_id=row.account_id,
        created_at=row.created_at,
        expires_at=row.expires_at,
        token_hash=row.token_hash,
    )


class SqlWorkshopRepository:
    def __init__(self, db: DbSession) -> None:
        self._db = db

    def add(self, workshop: Workshop) -> None:
        with _unique_workshop_name():
            self._db.execute(sa.insert(WorkshopRow).values(**asdict(workshop)))

    def update(self, workshop: Workshop) -> None:
        query = sa.update(WorkshopRow).where(WorkshopRow.id == workshop.id)
        with _unique_workshop_name():
            changed = self._db.scalar(query.values(**asdict(workshop)).returning(WorkshopRow.id))
        if changed is None:
            raise NotFoundError("No se encontró el taller")

    def get(self, workshop_id: str) -> Workshop | None:
        row = self._db.scalar(sa.select(WorkshopRow).where(WorkshopRow.id == workshop_id))
        return None if row is None else _to_workshop(row)

    def list_page(self, page: Page) -> PagedResult[Workshop]:
        by_name = (sa.collate(WorkshopRow.name, "NOCASE"), WorkshopRow.name)
        return fetch_page(self._db, sa.select(WorkshopRow).order_by(*by_name), page, _to_workshop)


class SqlAccountRepository:
    def __init__(self, db: DbSession) -> None:
        self._db = db

    def add(self, account: Account) -> None:
        with _unique_username():
            self._db.execute(sa.insert(AccountRow).values(**asdict(account)))

    def update(self, account: Account) -> None:
        query = sa.update(AccountRow).where(
            AccountRow.workshop_id == account.workshop_id, AccountRow.id == account.id
        )
        with _unique_username():
            changed = self._db.scalar(query.values(**asdict(account)).returning(AccountRow.id))
        if changed is None:
            raise AccountNotFoundError

    def get(self, workshop_id: str, account_id: str) -> Account | None:
        return self._find(AccountRow.workshop_id == workshop_id, AccountRow.id == account_id)

    def list_page(
        self, workshop_id: str, page: Page, role: Role | None = None
    ) -> PagedResult[Account]:
        query = sa.select(AccountRow).where(AccountRow.workshop_id == workshop_id)
        if role is not None:
            query = query.where(AccountRow.role == role)
        return fetch_page(self._db, query.order_by(AccountRow.username), page, _to_account)

    def find_by_username(self, username: str) -> Account | None:
        return self._find(AccountRow.username == username)

    def find_owner(self, account_id: str) -> Account | None:
        return self._find(AccountRow.id == account_id, AccountRow.role == Role.OWNER)

    def _find(self, *conditions: sa.ColumnElement[bool]) -> Account | None:
        row = self._db.scalar(sa.select(AccountRow).where(*conditions))
        return None if row is None else _to_account(row)


class SqlSessionRepository:
    def __init__(self, db: DbSession) -> None:
        self._db = db

    def add(self, session: Session) -> None:
        self._db.execute(sa.insert(SessionRow).values(**asdict(session)))

    def find_active(self, token_hash: str, now: datetime) -> ActiveSession | None:
        rows = self._db.execute(
            sa.select(SessionRow, AccountRow, WorkshopRow)
            .join(AccountRow, AccountRow.id == SessionRow.account_id)
            .join(WorkshopRow, WorkshopRow.id == AccountRow.workshop_id)
            .where(SessionRow.token_hash == token_hash)
        ).one_or_none()
        if rows is None:
            return None
        found = ActiveSession(_to_session(rows[0]), _to_account(rows[1]), _to_workshop(rows[2]))
        is_open = found.account.is_active and found.workshop.is_active
        return found if is_open and not found.session.is_expired(now) else None

    def extend(self, token_hash: str, expires_at: datetime) -> None:
        query = sa.update(SessionRow).where(SessionRow.token_hash == token_hash)
        self._db.execute(query.values(expires_at=expires_at))

    def delete(self, token_hash: str) -> None:
        self._db.execute(sa.delete(SessionRow).where(SessionRow.token_hash == token_hash))

    def delete_by_account(self, account_id: str, except_hash: str | None = None) -> None:
        query = sa.delete(SessionRow).where(SessionRow.account_id == account_id)
        if except_hash is not None:
            query = query.where(SessionRow.token_hash != except_hash)
        self._db.execute(query)

    def delete_by_workshop(self, workshop_id: str) -> None:
        members = sa.select(AccountRow.id).where(AccountRow.workshop_id == workshop_id)
        self._db.execute(sa.delete(SessionRow).where(SessionRow.account_id.in_(members)))

    def delete_expired(self, now: datetime) -> None:
        self._db.execute(sa.delete(SessionRow).where(SessionRow.expires_at <= now))


class SqlLoginAttemptsRepository:
    def __init__(self, db: DbSession) -> None:
        self._db = db

    def get(self, username_hash: str) -> LoginAttempts | None:
        row = self._db.scalar(
            sa.select(LoginAttemptRow).where(LoginAttemptRow.username_hash == username_hash)
        )
        if row is None:
            return None
        return LoginAttempts(
            username_hash=row.username_hash,
            failures=row.failures,
            last_attempt_at=row.last_attempt_at,
        )

    def save(self, attempts: LoginAttempts) -> None:
        values = asdict(attempts)
        self._db.execute(
            sqlite.insert(LoginAttemptRow)
            .values(**values)
            .on_conflict_do_update(index_elements=["username_hash"], set_=values)
        )

    def delete(self, username_hash: str) -> None:
        self._db.execute(
            sa.delete(LoginAttemptRow).where(LoginAttemptRow.username_hash == username_hash)
        )

    def delete_older_than(self, limit: datetime) -> None:
        self._db.execute(sa.delete(LoginAttemptRow).where(LoginAttemptRow.last_attempt_at < limit))


class SqlIdentityStore:
    def __init__(self, db: DbSession) -> None:
        self.workshops: WorkshopRepository = SqlWorkshopRepository(db)
        self.accounts: AccountRepository = SqlAccountRepository(db)
        self.sessions: SessionRepository = SqlSessionRepository(db)
        self.login_attempts: LoginAttemptsRepository = SqlLoginAttemptsRepository(db)
        self.audit: AuditLog = SqlAuditLog(db)


def identity_transaction(
    open_session: Callable[[], AbstractContextManager[DbSession]],
) -> IdentityTransaction:
    """De `open_session` depende que sirva para escribir o solo para leer."""

    @contextmanager
    def transaction() -> Iterator[IdentityStore]:
        with open_session() as db:
            yield SqlIdentityStore(db)

    return transaction
