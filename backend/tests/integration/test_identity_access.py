"""Entrar, salir y sesiones, con SQLite real y un reloj simulado."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta

import pytest
from identity_support import (
    NEW_PASSWORD,
    NOW,
    PASSWORD,
    WRONG_PASSWORD,
    FakeClock,
    SpyHasher,
    at_once,
    yielding,
)
from sqlalchemy import text
from structlog.testing import capture_logs

from app.config import Settings
from app.container import Container
from app.contexts.identity.adapters.security import Argon2PasswordHasher, hmac_fingerprint
from app.contexts.identity.application.access import Access
from app.contexts.identity.domain.account import Account
from app.contexts.identity.ports.repositories import IdentityStore, IdentityTransaction
from app.shared.clock import utc_now
from app.shared.errors import (
    DomainError,
    InvalidCredentialsError,
    TooManyAttemptsError,
    UnauthenticatedError,
)
from app.shared.principal import Principal, Role

Change = Callable[[IdentityStore, Account], None]


def _reset_password(store: IdentityStore, account: Account) -> None:
    store.accounts.update(replace(account, password_hash="hash-de-otra-contrasena"))


def _deactivate_account(store: IdentityStore, account: Account) -> None:
    store.accounts.update(replace(account, is_active=False))


def _deactivate_workshop(store: IdentityStore, account: Account) -> None:
    workshop = store.workshops.get(account.workshop_id)
    assert workshop is not None
    store.workshops.update(replace(workshop, is_active=False))


def _expire_password(store: IdentityStore, account: Account) -> None:
    store.accounts.update(replace(account, temporary_password_expires_at=NOW))


def _fail(access: Access, times: int, username: str = "paco") -> None:
    for _ in range(times):
        with pytest.raises(InvalidCredentialsError):
            access.log_in(username, WRONG_PASSWORD)


def _count(container: Container, table: str) -> int:
    with container.session_factory() as session:
        return int(session.execute(text(f"SELECT count(*) FROM {table}")).scalar_one())


# --- Entrar y salir


def test_right_password_opens_a_session(access: Access, paco: Account) -> None:
    """AC-002."""
    opened = access.log_in("paco", PASSWORD)

    current = access.identify(opened.token)
    assert current.active == opened.active
    assert current.active.account == paco
    assert current.active.principal == Principal(paco.id, paco.workshop_id, Role.OWNER)


def test_name_and_password_are_accepted_from_any_keyboard(
    access: Access, identity: IdentityTransaction, hasher: SpyHasher, paco: Account
) -> None:
    """AC-102: mayuscula inicial, espacio final y una eñe codificada en dos piezas."""
    with identity() as store:
        store.accounts.update(replace(paco, password_hash=hasher.hash("contrase\u00f1a larga")))

    assert access.log_in("Paco ", "contrasen\u0303a larga").active.account.id == paco.id


@pytest.mark.usefixtures("paco")
def test_logging_out_closes_only_that_session(access: Access) -> None:
    """AC-003."""
    phone, laptop = (access.log_in("paco", PASSWORD) for _ in range(2))

    access.log_out(phone.token)

    with pytest.raises(UnauthenticatedError):
        access.identify(phone.token)
    assert access.identify(laptop.token).active == laptop.active


@pytest.mark.usefixtures("paco")
def test_logging_in_closes_the_previous_session_of_that_browser(access: Access) -> None:
    first = access.log_in("paco", PASSWORD)

    second = access.log_in("paco", PASSWORD, previous_token=first.token)

    with pytest.raises(UnauthenticatedError):
        access.identify(first.token)
    assert access.identify(second.token).active == second.active


@pytest.mark.usefixtures("paco")
def test_session_stays_open_while_it_is_used(access: Access, clock: FakeClock) -> None:
    """AC-101."""
    token = access.log_in("paco", PASSWORD).token

    for _ in range(5):
        clock.advance(days=20)
        access.identify(token)
    clock.advance(days=30)

    with pytest.raises(UnauthenticatedError):
        access.identify(token)


@pytest.mark.usefixtures("paco")
def test_session_is_extended_once_a_day_at_most(access: Access, clock: FakeClock) -> None:
    """Cada prolongacion escribe en la base de datos y vuelve a enviar la cookie."""
    token = access.log_in("paco", PASSWORD).token

    clock.advance(hours=23)
    assert not access.identify(token).was_extended
    clock.advance(hours=1)
    extended = access.identify(token)
    assert extended.was_extended
    assert extended.active.session.expires_at == clock() + timedelta(days=30)
    assert not access.identify(token).was_extended


@pytest.mark.usefixtures("paco")
def test_identifying_does_not_wait_for_writers(
    access: Access, identity: IdentityTransaction
) -> None:
    """Se hace en cada peticion: no puede depender de que el worker termine de guardar."""
    opened = access.log_in("paco", PASSWORD)

    with identity():
        assert access.identify(opened.token).active == opened.active


@pytest.mark.usefixtures("paco")
def test_logging_in_cleans_up_only_what_has_expired(
    access: Access, clock: FakeClock, container: Container
) -> None:
    """Olvidar antes los fallos de otro nombre le quitaria la espera a quien ataca."""
    access.log_in("paco", PASSWORD)
    _fail(access, 1, "nadie")

    clock.advance(hours=24)
    access.log_in("paco", PASSWORD)
    assert (_count(container, "session"), _count(container, "login_attempt")) == (2, 1)

    clock.advance(days=29)
    access.log_in("paco", PASSWORD)
    assert (_count(container, "session"), _count(container, "login_attempt")) == (2, 0)


# --- Accesos fallidos


@pytest.mark.parametrize(
    "case",
    [
        ("nadie", PASSWORD, None),
        ("paco", WRONG_PASSWORD, None),
        ("paco", PASSWORD, _deactivate_account),
        ("paco", PASSWORD, _deactivate_workshop),
        ("paco", PASSWORD, _expire_password),
    ],
    ids=["unknown", "wrong_password", "account_off", "workshop_off", "expired_password"],
)
def test_failed_login_gives_no_clues(
    access: Access,
    identity: IdentityTransaction,
    hasher: SpyHasher,
    paco: Account,
    case: tuple[str, str, Change | None],
) -> None:
    """AC-105 y AC-201: el mismo error, y siempre tras comprobar una sola contrasena."""
    username, password, change = case
    if change is not None:
        with identity() as store:
            change(store, paco)

    with pytest.raises(InvalidCredentialsError):
        access.log_in(username, password)

    [checked] = hasher.checked
    assert not hasher.needs_rehash(checked), "con otro coste tardaria distinto"


@pytest.mark.parametrize("change", [_reset_password, _deactivate_account, _deactivate_workshop])
def test_right_password_is_useless_if_something_changes_meanwhile(
    access: Access,
    identity: IdentityTransaction,
    hasher: SpyHasher,
    paco: Account,
    container: Container,
    change: Change,
) -> None:
    """Argon2id tarda: entre tanto la pueden restablecer o desactivar (IDN-R007)."""

    def meanwhile() -> None:
        with identity() as store:
            change(store, paco)

    hasher.meanwhile = meanwhile

    with pytest.raises(InvalidCredentialsError):
        access.log_in("paco", PASSWORD)

    assert _count(container, "session") == 0


@pytest.mark.usefixtures("paco")
@pytest.mark.parametrize("username", ["paco", "nadie"])
def test_fifth_failure_makes_everyone_wait(
    access: Access, clock: FakeClock, hasher: SpyHasher, username: str
) -> None:
    """AC-103 y AC-104: tambien con la contrasena correcta, y exista o no el nombre."""
    _fail(access, 5, username)
    clock.advance(seconds=20)

    with pytest.raises(TooManyAttemptsError) as waiting:
        access.log_in(username, PASSWORD)

    assert waiting.value.details == {"retry_after_seconds": 40}
    assert len(hasher.checked) == 5


@pytest.mark.usefixtures("paco")
def test_after_the_wait_the_right_password_resets_the_count(
    access: Access, clock: FakeClock
) -> None:
    """AC-103. Insistir durante la espera no la alarga."""
    _fail(access, 5)
    for _ in range(3):
        clock.advance(seconds=15)
        with pytest.raises(TooManyAttemptsError):
            access.log_in("paco", PASSWORD)

    clock.advance(seconds=15)
    access.log_in("paco", PASSWORD)

    _fail(access, 4)
    access.log_in("paco", PASSWORD)


@pytest.mark.usefixtures("paco")
def test_simultaneous_attempts_check_a_single_password(
    container: Container, hasher: SpyHasher, clock: FakeClock
) -> None:
    """AC-110."""
    write, read = yielding(container.identity_transaction), container.identity_reading
    access = Access(write, read, hasher, hmac_fingerprint("clave inventada"), clock)
    _fail(access, 4)
    hasher.checked.clear()

    def attempt() -> str:
        try:
            access.log_in("paco", WRONG_PASSWORD)
        except DomainError as error:
            return error.code
        return "dentro"

    assert sorted(at_once(10, attempt)) == ["invalid_credentials"] + ["too_many_attempts"] * 9
    assert len(hasher.checked) == 1


# --- Lo que queda guardado y registrado


def test_failures_are_logged_without_the_typed_name(access: Access, paco: Account) -> None:
    """AC-210."""
    with capture_logs() as logs:
        _fail(access, 5)
        with pytest.raises(TooManyAttemptsError):
            access.log_in("paco", PASSWORD)
        _fail(access, 1, "nadie")

    level = {"log_level": "warning"}
    assert logs == [
        *[{"event": "login_failed", "account_id": paco.id} | level] * 5,
        {"event": "login_throttled", "account_id": paco.id} | level,
        {"event": "login_failed", "account_id": None} | level,
    ]


@pytest.mark.usefixtures("paco")
def test_nothing_secret_is_stored_or_logged(access: Access, settings: Settings) -> None:
    """AC-210. A veces se escribe la contrasena, por error, en el sitio del nombre."""
    typed_by_mistake = "otra-contrasena-en-mal-sitio"
    with capture_logs() as logs:
        opened = access.log_in("paco", PASSWORD)
        _fail(access, 1, typed_by_mistake)
        renewed = access.change_password(opened.active, PASSWORD, NEW_PASSWORD)

    wal = settings.database_path.with_name(settings.database_path.name + "-wal")
    stored = settings.database_path.read_bytes() + wal.read_bytes()
    assert b"paco" in stored
    for secret in (PASSWORD, NEW_PASSWORD, typed_by_mistake, opened.token, renewed.token):
        assert secret.encode() not in stored
        assert secret not in f"{logs} {opened} {renewed}"


@pytest.mark.usefixtures("paco")
def test_container_uses_the_configured_key(
    container: Container, identity: IdentityTransaction, settings: Settings
) -> None:
    """Con una clave conocida, de la huella se podria sacar el nombre escrito (IDN-R011)."""
    opened = container.access.log_in("paco", PASSWORD)

    token_hash = hmac_fingerprint(settings.secret_key.get_secret_value())(opened.token)
    with identity() as store:
        assert store.sessions.find_active(token_hash, utc_now()) == opened.active


def test_container_uses_the_agreed_cost_and_updates_old_hashes(
    container: Container, identity: IdentityTransaction, paco: Account
) -> None:
    """La cuenta se creo con otro coste. Al entrar se actualiza y nada mas cambia."""
    temporary = replace(paco, temporary_password_expires_at=utc_now() + timedelta(days=1))
    with identity() as store:
        store.accounts.update(temporary)

    container.access.log_in("paco", PASSWORD)

    with identity() as store:
        stored = store.accounts.get(paco.workshop_id, paco.id)
    assert stored is not None
    assert not Argon2PasswordHasher().needs_rehash(stored.password_hash)
    assert replace(stored, password_hash=paco.password_hash) == temporary
    assert container.access.log_in("paco", PASSWORD).active.account == stored
