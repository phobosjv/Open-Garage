"""Cuentas `admin`: se crean, se recuperan y se dan solo desde el servidor (IDN-R004)."""

from __future__ import annotations

from dataclasses import dataclass

from app.contexts.identity.domain.account import Account, normalize_username
from app.contexts.identity.domain.password import valid_new_password
from app.contexts.identity.domain.workshop import Workshop
from app.contexts.identity.ports.repositories import IdentityStore, IdentityTransaction
from app.contexts.identity.ports.security import Fingerprint, PasswordHasher
from app.shared.audit import AuditEntry
from app.shared.clock import Clock
from app.shared.errors import NotFoundError, ValidationError
from app.shared.principal import Role


@dataclass(frozen=True)
class FutureAdmin:
    """Lo que se ensena antes de confirmar."""

    username: str
    workshop_name: str


class AdminAccounts:
    """Aqui no hay una sesion que diga quien lo pide: por eso ninguna ruta puede usarla."""

    def __init__(
        self,
        write: IdentityTransaction,
        hasher: PasswordHasher,
        fingerprint: Fingerprint,
        clock: Clock,
    ) -> None:
        self._write = write
        self._hasher = hasher
        self._fingerprint = fingerprint
        self._clock = clock

    def create(self, workshop_name: str, username: str, password: str) -> Account:
        """Cada administrador nace con su propio taller."""
        password_hash = self._hasher.hash(valid_new_password(password, username))
        now = self._clock()
        workshop = Workshop.create(workshop_name, now)
        account = Account.server_admin(workshop.id, username, password_hash, now)
        with self._write() as store:
            store.workshops.add(workshop)
            store.accounts.add(account)
            store.audit.record(AuditEntry("workshop.created", workshop.id, None, workshop.id, now))
            store.audit.record(AuditEntry("account.created", account.id, None, workshop.id, now))
        return account

    def reset_password(self, username: str, password: str) -> None:
        """La elige su titular, delante del servidor: no es temporal."""
        username = normalize_username(username)
        password_hash = self._hasher.hash(valid_new_password(password, username))
        now = self._clock()
        with self._write() as store:
            account = store.accounts.find_by_username(username)
            if account is None or account.role is not Role.ADMIN:
                raise NotFoundError("No hay ninguna cuenta de administrador con ese nombre")
            store.accounts.update(account.with_own_password(password_hash))
            store.sessions.delete_by_account(account.id)
            store.login_attempts.delete(self._fingerprint(username))
            store.audit.record(
                AuditEntry("account.password_reset", account.id, None, account.workshop_id, now)
            )

    def future_admin(self, username: str) -> FutureAdmin:
        """Comprueba que se puede, sin cambiar nada."""
        with self._write() as store:
            account, workshop = self._owner_made_admin(store, username)
        return FutureAdmin(account.username, workshop.name)

    def make_admin(self, username: str) -> None:
        """Sus sesiones se cierran: al entrar otra vez, la web ya le ofrece la administracion."""
        now = self._clock()
        with self._write() as store:
            account, _ = self._owner_made_admin(store, username)
            store.accounts.update(account)
            store.sessions.delete_by_account(account.id)
            store.audit.record(
                AuditEntry("account.made_admin", account.id, None, account.workshop_id, now)
            )

    @staticmethod
    def _owner_made_admin(store: IdentityStore, username: str) -> tuple[Account, Workshop]:
        account = store.accounts.find_by_username(normalize_username(username))
        if account is None:
            raise NotFoundError("No hay ninguna cuenta con ese nombre")
        workshop = store.workshops.get(account.workshop_id)
        if workshop is None or not workshop.is_active:
            raise ValidationError("Su taller está desactivado")
        return account.made_admin(), workshop
