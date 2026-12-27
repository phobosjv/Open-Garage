"""Restaurar una copia de verdad, en `copias`, con la aplicacion entera (TEST-R004).

AC-004, AC-005, AC-106, AC-205, AC-206, AC-207 y ops_spec.md, «Restaurar, paso a paso».
"""

from __future__ import annotations

import io
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from documents_support import Json, on_disk, uploaded, url
from fastapi.testclient import TestClient
from identity_support import PASSWORD, FakeClock

from app.config import Settings
from app.container import Container
from app.contexts.identity.domain.account import Account
from app.contexts.ops.adapters.live_data import (
    LocalSourceFiles,
    LocalStoredFiles,
    SqliteLiveDatabase,
)
from app.contexts.ops.application.taking import TakeBackup
from app.contexts.ops.domain.backup import Backup, BackupFailedError, BackupOrigin, FailureReason
from app.contexts.ops.domain.request import BackupRequest, RequestKind
from app.platform.migrations import ALEMBIC_DIR, current_revision, head_revision

pytestmark = pytest.mark.usefixtures("no_initial_models")

SignIn = Callable[..., TestClient]


@pytest.fixture
def admin(signed_in: SignIn, ana: Account) -> TestClient:
    return signed_in(ana.username)


def take(container: Container, clock: FakeClock) -> Backup:
    """Una copia de ahora. Lo siguiente pasa una hora despues."""
    backup = container.take_backup.run(BackupOrigin.DAILY, clock())
    clock.advance(hours=1)
    return backup


def restore(container: Container, clock: FakeClock, backup: Backup, by: str) -> BackupRequest:
    """Lo que pide la web, y lo que hace `copias` despues."""
    request = BackupRequest.new(RequestKind.RESTORE, clock(), requested_by=by, backup_id=backup.id)
    assert container.ops_state.enqueue_alone(request)
    finished = container.serve_requests.run_next()
    assert finished is not None
    return finished


def previous(container: Container) -> Backup:
    [before] = [
        backup
        for backup in container.backup_store.list()
        if backup.origin is BackupOrigin.BEFORE_RESTORE
    ]
    return before


def stored(settings: Settings) -> set[str]:
    return {path.relative_to(settings.storage_root).as_posix() for path in on_disk(settings)}


def older_backup(container: Container, clock: FakeClock, folder: Path, *, broken: bool) -> Backup:
    """La de una version anterior. `broken`: con algo que hace fallar su migracion (AC-207)."""
    old = folder / "antigua.db"
    SqliteLiveDatabase(container.settings.database_path).copy_to(old)
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{old.as_posix()}")
    command.downgrade(config, "0011")
    if broken:
        with closing(sqlite3.connect(old)) as db:
            db.execute("CREATE TABLE document_brand (ya_estaba TEXT)")
            db.commit()
    files = LocalSourceFiles(container.settings.storage_root)
    older = TakeBackup(container.backup_store, SqliteLiveDatabase(old), files, "0.0.9")
    backup = older.run(BackupOrigin.DAILY, clock())
    clock.advance(hours=1)
    return backup


# --- Cuando sale bien


def test_the_data_of_the_backup_comes_back_in_every_workshop(
    admin: TestClient,
    owner: TestClient,
    signed_in: SignIn,
    app_container: Container,
    clock: FakeClock,
    category: str,
    ana: Account,
    paco: Account,
) -> None:
    """AC-004: el cliente vuelve, el documento de hoy ya no esta y el de la papelera vuelve."""
    customer = owner.post("/api/v1/customers", json={"name": "Cliente inventado"}).json()
    trashed = uploaded(owner, category, "frenos")
    backup = take(app_container, clock)
    assert owner.delete(f"/api/v1/customers/{customer['id']}").status_code == 204
    assert owner.patch(url(trashed), json={"is_trashed": True}).status_code == 200
    files_before = stored(app_container.settings)
    today = uploaded(admin, category, "embrague")
    [today_file] = stored(app_container.settings) - files_before

    finished = restore(app_container, clock, backup, ana.id)

    assert (finished.status.value, finished.reason, finished.backup_id) == ("done", None, backup.id)
    for closed in (admin, owner):
        assert closed.get("/api/v1/sessions/current").status_code == 401
    paco_again, ana_again = signed_in(paco.username), signed_in(ana.username, PASSWORD)
    assert paco_again.get(f"/api/v1/customers/{customer['id']}").status_code == 200
    assert paco_again.get(url(trashed)).json()["is_trashed"] is False
    assert ana_again.get(url(today)).status_code == 404
    assert today_file not in stored(app_container.settings)
    assert today_file in app_container.backup_store.manifest(previous(app_container).id).files
    assert not app_container.maintenance.is_on()


def test_the_restoration_is_in_the_restored_audit_log(
    admin: TestClient, app_container: Container, clock: FakeClock, ana: Account
) -> None:
    """OPS-R014: quien, que copia y cuando. Nada mas."""
    backup = take(app_container, clock)

    restore(app_container, clock, backup, ana.id)

    query = sa.text("SELECT action, target_id, actor_account_id, workshop_id FROM audit_log")
    with app_container.session_factory() as session:
        rows = session.execute(query).all()
    assert rows[-1] == ("backup.restored", backup.id, ana.id, None)


def test_maintenance_goes_on_before_the_previous_backup(
    app_container: Container, clock: FakeClock, monkeypatch: pytest.MonkeyPatch, ana: Account
) -> None:
    """Paso 3 antes que el 4: despues de la copia previa nadie cambia nada."""
    backup = take(app_container, clock)
    take_now = app_container.take_backup.run
    seen: list[bool] = []

    def spy(origin: BackupOrigin, *args: object) -> Backup:
        seen.append(app_container.maintenance.is_on())
        return take_now(origin, *args)  # type: ignore[arg-type]

    monkeypatch.setattr(app_container.take_backup, "run", spy)
    restore(app_container, clock, backup, ana.id)

    assert seen == [True]
    assert previous(app_container).expires_at is not None


def test_a_file_rewritten_in_the_same_place_comes_back(
    app_container: Container, clock: FakeClock, ana: Account
) -> None:
    """AC-106: como la version en PDF de un Word, que se rehace en su misma ruta."""
    files = app_container.file_store
    files.write("ab/cd/version.pdf", io.BytesIO(b"el pdf de antes"))
    backup = take(app_container, clock)
    files.replace("ab/cd/version.pdf", io.BytesIO(b"el pdf rehecho"))

    restore(app_container, clock, backup, ana.id)

    assert files.resolve("ab/cd/version.pdf").read_bytes() == b"el pdf de antes"


@pytest.mark.usefixtures("admin")
def test_a_backup_of_an_older_version_is_brought_up_to_date(
    signed_in: SignIn, app_container: Container, clock: FakeClock, tmp_path: Path, ana: Account
) -> None:
    """AC-005: queda en la ultima migracion, y se puede entrar y trabajar."""
    backup = older_backup(app_container, clock, tmp_path, broken=False)

    finished = restore(app_container, clock, backup, ana.id)

    assert finished.reason is None
    assert current_revision(app_container.engine) == head_revision()
    assert signed_in(ana.username).get("/api/v1/documents").status_code == 200


# --- Lo que no se restaura


def test_a_damaged_database_changes_nothing(
    admin: TestClient, app_container: Container, clock: FakeClock, category: str, ana: Account
) -> None:
    """AC-205: ni copia previa, ni mantenimiento, ni nada distinto."""
    backup = take(app_container, clock)
    app_container.backup_store.database_of(backup.id).write_bytes(b"no es una base de datos")
    today = uploaded(admin, category, "embrague")

    finished = restore(app_container, clock, backup, ana.id)

    assert (finished.status.value, finished.reason) == ("failed", "damaged")
    assert admin.get(url(today)).status_code == 200
    assert [each.origin for each in app_container.backup_store.list()] == [BackupOrigin.DAILY]
    assert not app_container.maintenance.is_on()


def test_a_backup_with_a_missing_file_changes_nothing(
    owner: TestClient, app_container: Container, clock: FakeClock, category: str, ana: Account
) -> None:
    """AC-205: le falta uno de sus contenidos."""
    uploaded(owner, category, "frenos")
    backup = take(app_container, clock)
    contents = (app_container.settings.backup_target_path / "ficheros").rglob("*/*/*")
    [content] = [each for each in contents if each.is_file()]
    content.unlink()

    finished = restore(app_container, clock, backup, ana.id)

    assert (finished.status.value, finished.reason) == ("failed", "damaged")
    assert len(app_container.backup_store.list()) == 1


def test_a_backup_of_a_newer_version_changes_nothing(
    app_container: Container, clock: FakeClock, ana: Account
) -> None:
    """AC-206: primero hay que actualizar la aplicacion."""
    backup = take(app_container, clock)
    with closing(sqlite3.connect(app_container.backup_store.database_of(backup.id))) as db:
        db.execute("UPDATE alembic_version SET version_num = '9999'")
        db.commit()

    finished = restore(app_container, clock, backup, ana.id)

    assert (finished.status.value, finished.reason) == ("failed", "newer_version")
    assert len(app_container.backup_store.list()) == 1
    assert not app_container.maintenance.is_on()


def test_a_backup_removed_after_asking_changes_nothing(
    app_container: Container, clock: FakeClock, ana: Account
) -> None:
    """La rotacion pudo quitarla entre que se pidio y `copias` la tomo."""
    backup = take(app_container, clock)
    app_container.backup_store.remove(backup.id)

    finished = restore(app_container, clock, backup, ana.id)

    assert (finished.status.value, finished.reason) == ("failed", "damaged")
    assert app_container.backup_store.list() == []
    assert not app_container.maintenance.is_on()


def test_without_the_previous_backup_nothing_is_restored(
    admin: TestClient,
    app_container: Container,
    clock: FakeClock,
    category: str,
    monkeypatch: pytest.MonkeyPatch,
    ana: Account,
) -> None:
    """Paso 4: sin ella no se podria volver atras. Se quita el mantenimiento."""
    backup = take(app_container, clock)
    today = uploaded(admin, category, "embrague")

    def no_room(*_args: object) -> Backup:
        raise BackupFailedError(FailureReason.STORAGE_FULL)

    monkeypatch.setattr(app_container.take_backup, "run", no_room)
    finished = restore(app_container, clock, backup, ana.id)

    assert (finished.status.value, finished.reason) == ("failed", "storage_full")
    assert admin.get(url(today)).status_code == 200
    assert not app_container.maintenance.is_on()


# --- Cuando falla a mitad


def test_a_migration_that_fails_goes_back_to_the_previous_backup(
    admin: TestClient,
    app_container: Container,
    clock: FakeClock,
    category: str,
    tmp_path: Path,
    ana: Account,
) -> None:
    """AC-207: vuelven los datos de la copia previa, y sin el mantenimiento."""
    backup = older_backup(app_container, clock, tmp_path, broken=True)
    today = uploaded(admin, category, "embrague")
    files_before = stored(app_container.settings)

    finished = restore(app_container, clock, backup, ana.id)

    assert (finished.status.value, finished.reason) == ("failed", "migration_failed")
    assert current_revision(app_container.engine) == head_revision()
    assert admin.get(url(today)).status_code == 200
    assert stored(app_container.settings) == files_before
    assert not app_container.maintenance.is_on()


def test_a_disk_that_fills_up_before_replacing_takes_away_what_it_added(
    owner: TestClient,
    app_container: Container,
    clock: FakeClock,
    category: str,
    monkeypatch: pytest.MonkeyPatch,
    ana: Account,
) -> None:
    """Solo se habia anadido: se quita, y los datos siguen como estaban."""
    documents: list[Json] = [uploaded(owner, category, name) for name in ("uno", "dos")]
    backup = take(app_container, clock)
    for path in stored(app_container.settings):
        app_container.file_store.delete(path)
    put = _fails_on_second_put(monkeypatch)

    finished = restore(app_container, clock, backup, ana.id)

    assert (finished.status.value, finished.reason) == ("failed", "storage_full")
    assert put == ["primera", "segunda"]
    assert stored(app_container.settings) == set()
    assert owner.get(url(documents[0])).status_code == 200
    assert not app_container.maintenance.is_on()


def _fails_on_second_put(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []
    real = LocalStoredFiles.put

    def put(self: LocalStoredFiles, path: str, content: io.BufferedIOBase, sha256: str) -> None:
        calls.append("primera" if not calls else "segunda")
        if len(calls) == 2:
            raise BackupFailedError(FailureReason.STORAGE_FULL)
        real(self, path, content, sha256)  # type: ignore[arg-type]

    monkeypatch.setattr(LocalStoredFiles, "put", put)
    return calls


def test_an_unexpected_error_after_replacing_goes_back(
    admin: TestClient,
    app_container: Container,
    clock: FakeClock,
    category: str,
    monkeypatch: pytest.MonkeyPatch,
    ana: Account,
) -> None:
    """No solo la migracion: cualquier fallo despues de sustituir la base."""
    backup = take(app_container, clock)
    today = uploaded(admin, category, "embrague")

    def broken() -> None:
        raise RuntimeError("fallo inventado")

    monkeypatch.setattr(app_container.access, "close_all_sessions", broken)
    with pytest.raises(RuntimeError):
        restore(app_container, clock, backup, ana.id)

    [failed] = [r for r in _requests(app_container) if r.kind is RequestKind.RESTORE]
    assert (failed.status.value, failed.reason) == ("failed", "unexpected_error")
    assert admin.get(url(today)).status_code == 200
    assert not app_container.maintenance.is_on()


def test_if_going_back_fails_maintenance_stays_on(
    app_container: Container, clock: FakeClock, monkeypatch: pytest.MonkeyPatch, ana: Account
) -> None:
    """Los datos no estan como deberian: mejor parada que mezclada."""
    backup = take(app_container, clock)
    live = app_container.live_database

    def broken(*_args: object) -> None:
        raise RuntimeError("fallo inventado")

    monkeypatch.setattr(live, "upgrade", broken)
    monkeypatch.setattr(live, "replace_with", _only_once(live.replace_with))
    with pytest.raises(RuntimeError):
        restore(app_container, clock, backup, ana.id)

    assert app_container.maintenance.is_on()


def _only_once(replace_with: Callable[[Path], None]) -> Callable[[Path], None]:
    done: list[Path] = []

    def first_time(source: Path) -> None:
        if done:
            raise RuntimeError("fallo inventado al volver atras")
        done.append(source)
        replace_with(source)

    return first_time


def _requests(container: Container) -> list[BackupRequest]:
    with closing(sqlite3.connect(container.settings.backup_target_path / "estado.db")) as db:
        ids = [row[0] for row in db.execute("SELECT id FROM backup_request")]
    return [request for each in ids if (request := container.ops_state.get(each)) is not None]
