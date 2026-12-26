"""Gestion de talleres y cuentas, siempre en nombre de alguien con la sesion abierta.

El hash de una contrasena se calcula antes de abrir la transaccion, nunca dentro
(PERS-R002).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime

from app.contexts.identity.domain.account import Account, AccountNotFoundError
from app.contexts.identity.domain.password import generate_temporary_password
from app.contexts.identity.domain.workshop import Workshop
from app.contexts.identity.ports.repositories import IdentityStore, IdentityTransaction
from app.contexts.identity.ports.security import Fingerprint, PasswordHasher
from app.shared.audit import AuditEntry
from app.shared.clock import Clock
from app.shared.errors import NotFoundError, UnauthenticatedError
from app.shared.pagination import Page, PagedResult
from app.shared.principal import Principal, Role


@dataclass(frozen=True)
class TemporaryPassword:
    """`text` solo viaja en la respuesta a quien la pide: aqui queda su hash (IDN-R005)."""

    account: Account
    text: str = field(repr=False)

    @property
    def expires_at(self) -> datetime:
        expires_at = self.account.temporary_password_expires_at
        assert expires_at is not None
        return expires_at


@contextmanager
def _on_behalf_of(actor: Principal, write: IdentityTransaction) -> Iterator[IdentityStore]:
    """Escribe solo si `actor` sigue activo: lo estaba al llegar su peticion, pero quiza ya no.

    Sin esto, dos responsables que se desactivan a la vez dejarian el taller sin ninguno.
    """
    with write() as store:
        account = store.accounts.get(actor.workshop_id, actor.account_id)
        workshop = store.workshops.get(actor.workshop_id)
        if not (account and account.is_active and workshop and workshop.is_active):
            raise UnauthenticatedError
        yield store


def _entry(action: str, account: Account, actor: Principal, now: datetime) -> AuditEntry:
    return AuditEntry(action, account.id, actor.account_id, account.workshop_id, now)


class Accounts:
    """Las cuentas de un taller las llevan sus responsables (IDN-R003)."""

    def __init__(
        self,
        write: IdentityTransaction,
        read: IdentityTransaction,
        hasher: PasswordHasher,
        fingerprint: Fingerprint,
        clock: Clock,
    ) -> None:
        self._write = write
        self._read = read
        self._hasher = hasher
        self._fingerprint = fingerprint
        self._clock = clock

    def list_page(self, actor: Principal, page: Page) -> PagedResult[Account]:
        actor.require_role(Role.OWNER, Role.ADMIN)
        with self._read() as store:
            return store.accounts.list_page(actor.workshop_id, page)

    def create(self, actor: Principal, username: str, role: Role) -> TemporaryPassword:
        password = generate_temporary_password()
        password_hash = self._hasher.hash(password)
        now = self._clock()
        account = Account.created_by(actor, username, role, password_hash, now)
        with _on_behalf_of(actor, self._write) as store:
            store.accounts.add(account)
            store.audit.record(_entry("account.created", account, actor, now))
        return TemporaryPassword(account, password)

    def set_active(self, actor: Principal, account_id: str, is_active: bool) -> Account:
        now = self._clock()
        with _on_behalf_of(actor, self._write) as store:
            account = store.accounts.get(actor.workshop_id, account_id)
            if account is None:
                raise AccountNotFoundError
            changed = account.reactivated_by(actor) if is_active else account.deactivated_by(actor)
            if changed != account:
                store.accounts.update(changed)
                # Al reactivarla no hay ninguna.
                store.sessions.delete_by_account(account.id)
                action = "account.reactivated" if is_active else "account.deactivated"
                store.audit.record(_entry(action, account, actor, now))
        return changed

    def reset_password(self, actor: Principal, account_id: str) -> TemporaryPassword:
        """El `admin` llega ademas a los responsables de otros talleres (ADR-0016)."""
        password = generate_temporary_password()
        password_hash = self._hasher.hash(password)
        now = self._clock()
        with _on_behalf_of(actor, self._write) as store:
            account = store.accounts.get(actor.workshop_id, account_id)
            if account is None and actor.role is Role.ADMIN:
                account = store.accounts.find_owner(account_id)
            if account is None:
                raise AccountNotFoundError
            changed = account.password_reset_by(actor, password_hash, now)
            store.accounts.update(changed)
            store.sessions.delete_by_account(account.id)
            store.login_attempts.delete(self._fingerprint(account.username))
            store.audit.record(_entry("account.password_reset", account, actor, now))
        return TemporaryPassword(changed, password)


class Workshops:
    """Solo para el `admin`. De otro taller ve su nombre, su estado y sus responsables."""

    def __init__(
        self,
        write: IdentityTransaction,
        read: IdentityTransaction,
        hasher: PasswordHasher,
        clock: Clock,
    ) -> None:
        self._write = write
        self._read = read
        self._hasher = hasher
        self._clock = clock

    def list_page(self, actor: Principal, page: Page) -> PagedResult[Workshop]:
        actor.require_role(Role.ADMIN)
        with self._read() as store:
            return store.workshops.list_page(page)

    def get(self, actor: Principal, workshop_id: str) -> Workshop:
        actor.require_role(Role.ADMIN)
        with self._read() as store:
            return _find_workshop(store, workshop_id)

    def list_owners(self, actor: Principal, workshop_id: str, page: Page) -> PagedResult[Account]:
        actor.require_role(Role.ADMIN)
        with self._read() as store:
            workshop = _find_workshop(store, workshop_id)
            return store.accounts.list_page(workshop.id, page, Role.OWNER)

    def create(
        self, actor: Principal, name: str, owner_username: str
    ) -> tuple[Workshop, TemporaryPassword]:
        """Con su primer responsable. El `admin` no puede anadir otros despues (IDN-R003)."""
        actor.require_role(Role.ADMIN)
        password = generate_temporary_password()
        password_hash = self._hasher.hash(password)
        now = self._clock()
        workshop = Workshop.create(name, now)
        owner = Account.first_owner(workshop.id, owner_username, password_hash, now)
        with _on_behalf_of(actor, self._write) as store:
            store.workshops.add(workshop)
            store.accounts.add(owner)
            created = AuditEntry(
                "workshop.created", workshop.id, actor.account_id, workshop.id, now
            )
            store.audit.record(created)
            store.audit.record(_entry("account.created", owner, actor, now))
        return workshop, TemporaryPassword(owner, password)

    def change(
        self, actor: Principal, workshop_id: str, name: str | None, is_active: bool | None
    ) -> Workshop:
        """Con `None`, ese dato se queda como esta."""
        actor.require_role(Role.ADMIN)
        now = self._clock()
        with _on_behalf_of(actor, self._write) as store:
            before = _find_workshop(store, workshop_id)
            after = before if name is None else before.renamed_by(actor, name)
            if is_active is not None:
                after = after.reactivated_by(actor) if is_active else after.deactivated_by(actor)
            store.workshops.update(after)
            if not after.is_active:
                store.sessions.delete_by_workshop(after.id)
            for action in _actions(before, after):
                store.audit.record(AuditEntry(action, after.id, actor.account_id, after.id, now))
        return after


def _find_workshop(store: IdentityStore, workshop_id: str) -> Workshop:
    workshop = store.workshops.get(workshop_id)
    if workshop is None:
        raise NotFoundError("No se encontró el taller")
    return workshop


def _actions(before: Workshop, after: Workshop) -> Iterator[str]:
    """Lo que ha cambiado de verdad: repetir un cambio no se anota."""
    if after.name != before.name:
        yield "workshop.renamed"
    if after.is_active != before.is_active:
        yield "workshop.reactivated" if after.is_active else "workshop.deactivated"
