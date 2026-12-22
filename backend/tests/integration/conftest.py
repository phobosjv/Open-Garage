"""La base de datos ya migrada, tal como la encuentra la aplicacion."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from identity_support import PASSWORD, FakeClock, SpyHasher

from app.config import Settings
from app.container import Container
from app.contexts.identity.adapters.security import hmac_fingerprint
from app.contexts.identity.application.access import Access
from app.contexts.identity.domain.account import Account
from app.contexts.identity.domain.workshop import Workshop
from app.contexts.identity.ports.repositories import IdentityTransaction
from app.platform.migrations import migrate


@pytest.fixture
def container(settings: Settings) -> Iterator[Container]:
    migrate(settings)
    container = Container(settings)
    yield container
    container.engine.dispose()


@pytest.fixture
def identity(container: Container) -> IdentityTransaction:
    return container.identity_transaction


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def hasher() -> SpyHasher:
    return SpyHasher()


@pytest.fixture
def access(container: Container, hasher: SpyHasher, clock: FakeClock) -> Access:
    return Access(
        write=container.identity_transaction,
        read=container.identity_reading,
        hasher=hasher,
        fingerprint=hmac_fingerprint(container.settings.secret_key.get_secret_value()),
        clock=clock,
    )


@pytest.fixture
def paco(identity: IdentityTransaction, hasher: SpyHasher, clock: FakeClock) -> Account:
    """Responsable de un taller, con su contrasena definitiva."""
    workshop = Workshop.create("Taller Sur", clock())
    password_hash = hasher.hash(PASSWORD)
    account = Account.first_owner(workshop.id, "paco", password_hash, clock())
    account = account.with_own_password(password_hash)
    with identity() as store:
        store.workshops.add(workshop)
        store.accounts.add(account)
    return account
