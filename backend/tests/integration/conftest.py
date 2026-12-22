"""La base de datos ya migrada, tal como la encuentra la aplicacion."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from app.config import Settings
from app.container import Container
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
