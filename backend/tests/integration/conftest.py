"""La base de datos ya migrada, tal como la encuentra la aplicacion."""

from __future__ import annotations

import shutil
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing
from pathlib import Path

import pytest
import sqlalchemy as sa
from documents_support import Json, uploaded
from fastapi import FastAPI
from fastapi.testclient import TestClient
from identity_support import PASSWORD, FakeClock, SpyHasher
from jobs_support import FakeHandler, NewRunner, UploadOne

from app.config import Settings
from app.container import Container
from app.contexts.identity.adapters.security import hmac_fingerprint
from app.contexts.identity.application.access import Access
from app.contexts.identity.domain.account import Account
from app.contexts.identity.domain.workshop import Workshop
from app.contexts.identity.ports.repositories import IdentityTransaction
from app.contexts.jobs.domain.job import JobKind
from app.contexts.jobs.ports.handlers import JobHandlers, StopRequested
from app.main import create_app
from app.platform.db import Base, unit_of_work
from app.platform.migrations import migrate
from app.shared.ids import new_id
from app.shared.pagination import Page
from app.shared.principal import Role
from app.worker.runner import JobRunner

TEMPLATE_KEY = "clave-de-prueba-solo-para-migrar-una-vez"


@pytest.fixture(scope="session")
def catalog_database(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Migrar una vez y copiar: la lista de modelos haria lenta cada prueba.

    Con el catalogo de codigos de averia de partida, el de verdad (AC-401).
    """
    folder = tmp_path_factory.mktemp("migrada")
    with pytest.MonkeyPatch.context() as patch:
        for name in Settings.model_fields:
            patch.delenv(name.upper(), raising=False)
        database = folder / "taller.db"
        settings = Settings(_env_file=None, secret_key=TEMPLATE_KEY, database_path=database)
    migrate(settings)
    return settings.database_path


@pytest.fixture(scope="session")
def migrated_database(tmp_path_factory: pytest.TempPathFactory, catalog_database: Path) -> Path:
    """La misma, sin el catalogo de codigos de averia.

    Con el, cada copia y cada lectura de `saved` moverian 43 MB. Las pruebas de `obd` usan uno
    pequeño e inventado; las del catalogo de partida, `catalog_database`.
    """
    database = tmp_path_factory.mktemp("sin-catalogo") / "taller.db"
    shutil.copy(catalog_database, database)
    with closing(sqlite3.connect(database)) as db:
        db.execute("DELETE FROM trouble_code")
        db.commit()
        db.execute("VACUUM")
    return database


@pytest.fixture
def container(settings: Settings, migrated_database: Path) -> Iterator[Container]:
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(migrated_database, settings.database_path)
    container = Container(settings)
    yield container
    container.engine.dispose()


@pytest.fixture
def no_initial_models(container: Container) -> None:
    """Sin la lista de partida: cada prueba ve solo los modelos que crea."""
    with unit_of_work(container.session_factory) as session:
        session.execute(sa.text("DELETE FROM vehicle_model"))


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


@pytest.fixture
def add_account(
    identity: IdentityTransaction, hasher: SpyHasher, clock: FakeClock
) -> Callable[..., Account]:
    """Una cuenta mas, con su contrasena definitiva, sin pasar por la aplicacion."""

    def add(workshop_id: str, username: str, role: Role = Role.USER) -> Account:
        account = Account(
            id=new_id(),
            workshop_id=workshop_id,
            username=username,
            role=role,
            created_at=clock(),
            password_hash=hasher.hash(PASSWORD),
        )
        with identity() as store:
            store.accounts.add(account)
        return account

    return add


@pytest.fixture
def saved(container: Container) -> Callable[[], dict[str, list[sa.Row]]]:
    """Todo lo guardado, tabla a tabla. Sirve para ver que nada ha cambiado."""

    def read() -> dict[str, list[sa.Row]]:
        with container.engine.connect() as connection:
            return {
                table.name: list(connection.execute(table.select().order_by(*table.primary_key)))
                for table in Base.metadata.sorted_tables
            }

    return read


@pytest.fixture
def app_container(container: Container, clock: FakeClock, hasher: SpyHasher) -> Iterator[Container]:
    """Lo mismo que usa la aplicacion, salvo el reloj y el coste de Argon2id."""
    app_container = Container(container.settings, clock, hasher)
    yield app_container
    app_container.engine.dispose()


@pytest.fixture
def ana(app_container: Container) -> Account:
    """Cuenta `admin`, con su propio taller."""
    return app_container.admin_accounts.create("Taller Norte", "ana", PASSWORD)


@pytest.fixture
def app(app_container: Container) -> FastAPI:
    return create_app(container=app_container)


@pytest.fixture
def new_browser(app: FastAPI) -> Callable[[], TestClient]:
    """Cada navegador guarda sus cookies. Sin HTTPS no enviaria la de sesion."""
    return lambda: TestClient(app, base_url="https://testserver")


@pytest.fixture
def signed_in(new_browser: Callable[[], TestClient]) -> Callable[..., TestClient]:
    """Un navegador con la sesion ya abierta."""

    def sign_in(username: str, password: str = PASSWORD) -> TestClient:
        browser = new_browser()
        credentials = {"username": username, "password": password}
        assert browser.post("/api/v1/sessions", json=credentials).status_code == 201
        return browser

    return sign_in


@pytest.fixture
def owner(signed_in: Callable[..., TestClient], paco: Account) -> TestClient:
    return signed_in(paco.username)


@pytest.fixture
def category(app_container: Container) -> str:
    """Una cualquiera."""
    with app_container.taxonomy_reading() as store:
        return store.categories.list_page(Page(1)).items[0].id


@pytest.fixture
def upload_one(owner: TestClient, category: str, clock: FakeClock) -> UploadOne:
    """Cada uno, un segundo despues del anterior."""

    def upload(name: str) -> Json:
        clock.advance(seconds=1)
        return uploaded(owner, category, name)

    return upload


@pytest.fixture
def runner_with(app_container: Container, clock: FakeClock) -> NewRunner:
    """El worker con ese procesador, o sin ninguno."""

    def create(handler: FakeHandler | None, stop: StopRequested = lambda: False) -> JobRunner:
        handlers: JobHandlers = {} if handler is None else {JobKind.PREPARE_DOCUMENT: handler}
        return JobRunner(app_container.jobs_transaction, handlers, clock, stop)

    return create
