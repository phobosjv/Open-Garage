"""Lo que `identity` necesita guardar y como lo pide (ARCH-R003)."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from app.contexts.identity.domain.account import Account
from app.contexts.identity.domain.installation import Installation
from app.contexts.identity.domain.login_attempts import LoginAttempts
from app.contexts.identity.domain.session import Session
from app.contexts.identity.domain.workshop import Workshop
from app.shared.audit import AuditLog
from app.shared.pagination import Page, PagedResult
from app.shared.principal import Principal, Role


@dataclass(frozen=True)
class ActiveSession:
    session: Session
    account: Account
    workshop: Workshop

    @property
    def principal(self) -> Principal:
        return Principal(self.account.id, self.workshop.id, self.account.role)


class WorkshopRepository(Protocol):
    """`add` y `update` lanzan ConflictError si el nombre esta ocupado."""

    def add(self, workshop: Workshop) -> None: ...
    def update(self, workshop: Workshop) -> None: ...
    def get(self, workshop_id: str) -> Workshop | None: ...
    def list_page(self, page: Page) -> PagedResult[Workshop]: ...


class AccountRepository(Protocol):
    """`add` y `update` lanzan ConflictError si el nombre esta ocupado en cualquier taller.

    Todo lo demas se limita a un taller (WKS-R003), con dos excepciones.
    """

    def add(self, account: Account) -> None: ...
    def update(self, account: Account) -> None: ...
    def get(self, workshop_id: str, account_id: str) -> Account | None: ...
    def list_page(
        self, workshop_id: str, page: Page, role: Role | None = None
    ) -> PagedResult[Account]: ...

    def find_by_username(self, username: str) -> Account | None:
        """Solo para el acceso, que aun no conoce el taller, y los comandos del servidor."""

    def find_owner(self, account_id: str) -> Account | None:
        """Solo para que el `admin` restablezca una contrasena. Ignora otros roles."""


class SessionRepository(Protocol):
    def add(self, session: Session) -> None: ...

    def find_active(self, token_hash: str, now: datetime) -> ActiveSession | None:
        """None tambien si ha caducado, o si la cuenta o el taller estan desactivados."""

    def extend(self, token_hash: str, expires_at: datetime) -> None: ...
    def delete(self, token_hash: str) -> None: ...
    def delete_by_account(self, account_id: str, except_hash: str | None = None) -> None: ...
    def delete_by_workshop(self, workshop_id: str) -> None: ...
    def delete_expired(self, now: datetime) -> None: ...
    def delete_all(self) -> None: ...


class LoginAttemptsRepository(Protocol):
    def get(self, username_hash: str) -> LoginAttempts | None: ...
    def save(self, attempts: LoginAttempts) -> None: ...
    def delete(self, username_hash: str) -> None: ...
    def delete_older_than(self, limit: datetime) -> None: ...


class InstallationRepository(Protocol):
    def get(self) -> Installation:
        """Siempre hay una: la migracion la crea con el nombre de partida y sin logo."""

    def update(self, installation: Installation) -> None: ...


class IdentityStore(Protocol):
    """Los repositorios del modulo dentro de una misma transaccion (IDN-R013)."""

    workshops: WorkshopRepository
    accounts: AccountRepository
    sessions: SessionRepository
    login_attempts: LoginAttemptsRepository
    installation: InstallationRepository
    audit: AuditLog


IdentityTransaction = Callable[[], AbstractContextManager[IdentityStore]]
