"""Entrar, salir y cambiar la propia contrasena."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime

from app.contexts.identity.domain.account import Account, normalize_username
from app.contexts.identity.domain.login_attempts import FORGET_AFTER, LoginAttempts
from app.contexts.identity.domain.password import (
    generate_temporary_password,
    normalize_password,
    valid_new_password,
)
from app.contexts.identity.domain.session import Session, new_token
from app.contexts.identity.domain.workshop import Workshop
from app.contexts.identity.ports.repositories import (
    ActiveSession,
    IdentityStore,
    IdentityTransaction,
)
from app.contexts.identity.ports.security import Fingerprint, PasswordHasher
from app.platform.logging import get_logger
from app.shared.clock import Clock
from app.shared.errors import (
    InvalidCredentialsError,
    TooManyAttemptsError,
    UnauthenticatedError,
    ValidationError,
)
from app.shared.principal import Principal


@dataclass(frozen=True)
class OpenedSession:
    """`token` solo viaja en la cookie de quien entra: ni se guarda ni se registra."""

    active: ActiveSession
    token: str = field(repr=False)


@dataclass(frozen=True)
class CurrentSession:
    active: ActiveSession
    was_extended: bool


class Access:
    """La contrasena se comprueba siempre entre dos transacciones, nunca dentro (PERS-R002)."""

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
        self._log = get_logger("identity")
        # Se comprueba cuando el nombre no existe, para tardar lo mismo (IDN-R009).
        self._unknown_account_hash = hasher.hash(generate_temporary_password())

    def log_in(
        self, username: str, password: str, previous_token: str | None = None
    ) -> OpenedSession:
        """`previous_token`: la sesion que ya tenia ese navegador, que se cierra."""
        username, password = normalize_username(username), normalize_password(password)
        account = self._count_attempt(username)
        matches = self._matches(account, password)
        opened = self._enter(account, password, previous_token) if account and matches else None
        if opened is None:
            self._log_attempt("login_failed", account)
            raise InvalidCredentialsError
        return opened

    def identify(self, token: str) -> CurrentSession:
        now = self._clock()
        token_hash = self._fingerprint(token)
        with self._read() as store:
            active = store.sessions.find_active(token_hash, now)
        if active is None:
            raise UnauthenticatedError
        if not active.session.should_be_extended(now):
            return CurrentSession(active, was_extended=False)

        extended = active.session.extended(now)
        with self._write() as store:
            store.sessions.extend(token_hash, extended.expires_at)
        return CurrentSession(replace(active, session=extended), was_extended=True)

    def log_out(self, token: str) -> None:
        with self._write() as store:
            store.sessions.delete(self._fingerprint(token))

    def change_password(self, active: ActiveSession, current: str, new: str) -> OpenedSession:
        """Cierra todas las sesiones de la cuenta y abre otra para este navegador (IDN-R007)."""
        username, current = active.account.username, normalize_password(current)
        new_password = valid_new_password(new, username, current)
        account = self._count_attempt(username)
        if not self._matches(account, current):
            self._log_attempt("login_failed", account)
            raise ValidationError(
                "La contraseña actual no es correcta", {"fields": ["current_password"]}
            )

        password_hash = self._hasher.hash(new_password)
        now = self._clock()
        with self._write() as store:
            # Si entre tanto la han restablecido o desactivado, esta sesion ya esta cerrada.
            current_state = store.sessions.find_active(active.session.token_hash, now)
            if current_state is None:
                raise UnauthenticatedError
            changed = current_state.account.with_own_password(password_hash)
            store.accounts.update(changed)
            store.sessions.delete_by_account(changed.id)
            return self._open_session(store, changed, current_state.workshop, now)

    def confirm_password(self, actor: Principal, password: str) -> bool:
        """Para lo que pide repetirla, como restaurar una copia (OPS-R008).

        Cuenta como un intento de entrar, con su espera (SEC-R004). Acertar borra los fallos.
        """
        with self._read() as store:
            account = store.accounts.get(actor.workshop_id, actor.account_id)
        if account is None:
            raise UnauthenticatedError
        counted = self._count_attempt(account.username)
        if not self._matches(counted, normalize_password(password)):
            self._log_attempt("login_failed", counted)
            return False
        with self._write() as store:
            store.login_attempts.delete(self._fingerprint(account.username))
        return True

    def close_all_sessions(self) -> None:
        """Las de todas las cuentas, como tras restaurar una copia (OPS-R009).

        Las sesiones guardadas en la copia volverian a valer, tambien las de alguien a quien se
        quito el acceso despues.
        """
        with self._write() as store:
            store.sessions.delete_all()

    def _count_attempt(self, username: str) -> Account | None:
        """Antes de comprobar la contrasena: si no, muchos a la vez evitarian la espera."""
        now = self._clock()
        username_hash = self._fingerprint(username)
        with self._write() as store:
            account = store.accounts.find_by_username(username)
            attempts = store.login_attempts.get(username_hash) or LoginAttempts.none_yet(
                username_hash, now
            )
            wait = attempts.wait_left(now)
            if not wait:
                store.login_attempts.save(attempts.with_attempt(now))
        if wait:
            self._log_attempt("login_throttled", account)
            raise TooManyAttemptsError(wait)
        return account

    def _matches(self, account: Account | None, password: str) -> bool:
        password_hash = account.password_hash if account else self._unknown_account_hash
        return self._hasher.verify(password_hash, password)

    def _enter(
        self, account: Account, password: str, previous_token: str | None
    ) -> OpenedSession | None:
        updated = self._with_current_cost(account, password)
        now = self._clock()
        with self._write() as store:
            workshop = store.workshops.get(account.workshop_id)
            # Pueden haberla restablecido o desactivado mientras se comprobaba.
            is_same = store.accounts.get(account.workshop_id, account.id) == account
            if not (is_same and account.can_log_in(now) and workshop and workshop.is_active):
                return None
            if previous_token is not None:
                store.sessions.delete(self._fingerprint(previous_token))
            store.accounts.update(updated)
            store.sessions.delete_expired(now)
            store.login_attempts.delete_older_than(now - FORGET_AFTER)
            return self._open_session(store, updated, workshop, now)

    def _with_current_cost(self, account: Account, password: str) -> Account:
        """Solo al entrar se conoce la contrasena para volver a calcular su hash."""
        if not self._hasher.needs_rehash(account.password_hash):
            return account
        return replace(account, password_hash=self._hasher.hash(password))

    def _open_session(
        self, store: IdentityStore, account: Account, workshop: Workshop, now: datetime
    ) -> OpenedSession:
        token = new_token()
        session = Session.opened(account.id, self._fingerprint(token), now)
        store.sessions.add(session)
        store.login_attempts.delete(self._fingerprint(account.username))
        return OpenedSession(ActiveSession(session, account, workshop), token)

    def _log_attempt(self, event: str, account: Account | None) -> None:
        """Nunca el nombre escrito: a veces es la contrasena, por error (IDN-R011)."""
        self._log.warning(event, account_id=account.id if account else None)
