"""Migraciones automaticas con copia previa (FND-R002, FND-R003)."""

from __future__ import annotations

import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from sqlalchemy.exc import OperationalError

from app.config import Settings, get_settings
from app.platform import migrations
from app.platform.db import create_db_engine
from app.platform.migrations import ALEMBIC_DIR, current_revision, head_revision, migrate

REVISION = '''"""Migracion de prueba."""

from alembic import op

revision = "{revision}"
down_revision = {previous!r}
branch_labels = None
depends_on = None


def upgrade() -> None:
    {upgrade}


def downgrade() -> None:
    pass
'''


@pytest.fixture
def script_dir(tmp_path: Path) -> Path:
    """Historial propio, con una sola revision: el real crece con cada modulo."""
    target = tmp_path / "alembic"
    shutil.copytree(ALEMBIC_DIR, target, ignore=shutil.ignore_patterns("versions"))
    (target / "versions").mkdir()
    _add_revision(target, "0001", None, "SELECT 1")
    return target


def _add_revision(script_dir: Path, revision: str, previous: str | None, *sql: str) -> None:
    path = script_dir / "versions" / f"{revision}.py"
    upgrade = "\n    ".join(f'op.execute("{each}")' for each in sql)
    path.write_text(REVISION.format(revision=revision, previous=previous, upgrade=upgrade))


def _revision(settings: Settings) -> str | None:
    engine = create_db_engine(settings.database_url)
    try:
        return current_revision(engine)
    finally:
        engine.dispose()


def _copies(settings: Settings) -> list[Path]:
    return sorted((settings.backup_target_path / "pre-migracion").glob("*.db"))


def test_first_start_creates_database_without_copy(settings: Settings) -> None:
    """AC-001."""
    assert migrate(settings) is None
    assert head_revision() is not None
    assert _revision(settings) == head_revision()
    assert _copies(settings) == []


def test_start_without_pending_changes_makes_no_copy(settings: Settings) -> None:
    """AC-101."""
    migrate(settings)

    assert migrate(settings) is None
    assert _copies(settings) == []


def test_pending_migration_copies_data_first(settings: Settings, script_dir: Path) -> None:
    """AC-003."""
    migrate(settings, script_dir)
    with closing(sqlite3.connect(settings.database_path)) as db:
        db.execute("CREATE TABLE previous (id INTEGER)")
        db.execute("INSERT INTO previous VALUES (7)")
        db.commit()
    _add_revision(script_dir, "0002", "0001", "CREATE TABLE sample (id INTEGER)")

    copy = migrate(settings, script_dir)

    assert _revision(settings) == "0002"
    assert copy is not None
    with closing(sqlite3.connect(copy)) as db:
        assert db.execute("SELECT id FROM previous").fetchall() == [(7,)]
        assert db.execute("SELECT version_num FROM alembic_version").fetchall() == [("0001",)]


def test_only_last_five_copies_are_kept(settings: Settings, script_dir: Path) -> None:
    """AC-102."""
    migrate(settings, script_dir)
    for number in range(2, 8):
        _add_revision(script_dir, f"{number:04}", f"{number - 1:04}", "SELECT 1")
        migrate(settings, script_dir)

    kept = [copy.stem.split("_")[1] for copy in _copies(settings)]
    assert kept == ["0002", "0003", "0004", "0005", "0006"]


def test_failed_migration_keeps_the_copy(settings: Settings, script_dir: Path) -> None:
    """AC-202."""
    migrate(settings, script_dir)
    _add_revision(script_dir, "0002", "0001", "INSERT INTO no_existe VALUES (1)")

    with pytest.raises(OperationalError):
        migrate(settings, script_dir)

    assert _revision(settings) == "0001"
    assert len(_copies(settings)) == 1


def test_failed_update_changes_nothing_and_can_be_repeated(
    settings: Settings, script_dir: Path
) -> None:
    """AC-209: la segunda falla cuando la primera ya esta y ella misma va por la mitad."""
    migrate(settings, script_dir)
    _add_revision(script_dir, "0002", "0001", "CREATE TABLE first (id INTEGER)")
    create, wrong = "CREATE TABLE second (id INTEGER)", "INSERT INTO no_existe VALUES (1)"
    _add_revision(script_dir, "0003", "0002", create, wrong)

    with pytest.raises(OperationalError):
        migrate(settings, script_dir)
    assert _revision(settings) == "0001"

    _add_revision(script_dir, "0003", "0002", create)
    migrate(settings, script_dir)
    assert _revision(settings) == "0003"


def test_failed_migration_stops_startup(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-202: la salida con error impide que Docker arranque la API y el worker."""

    def broken(_settings: Settings) -> None:
        raise RuntimeError("fallo simulado")

    monkeypatch.setattr(migrations, "get_settings", lambda: settings)
    monkeypatch.setattr(migrations, "migrate", broken)

    with pytest.raises(SystemExit) as stopped:
        migrations.main()

    assert stopped.value.code not in (0, None)


def test_a_restoration_in_progress_is_left_to_copias(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """OPS-R009: la base puede estar a medio restaurar. `copias` la termina y la pone al dia;
    `migrate` termina bien, para que arranquen la API, el worker y `copias`.
    """

    def broken(_settings: Settings) -> None:
        raise RuntimeError("no debe migrar")

    monkeypatch.setattr(migrations, "get_settings", lambda: settings)
    monkeypatch.setattr(migrations, "migrate", broken)
    settings.maintenance_flag.parent.mkdir(parents=True)
    settings.maintenance_flag.touch()

    migrations.main()


def test_a_backup_disk_that_fails_does_not_stop_the_update(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Como la API: sin el disco de las copias no se puede estar restaurando."""

    class Unreadable:
        def is_file(self) -> bool:
            raise PermissionError(13, "sin permiso")

    monkeypatch.setattr(migrations, "get_settings", lambda: settings)
    monkeypatch.setattr(Settings, "maintenance_flag", property(lambda _settings: Unreadable()))

    migrations.main()

    assert _revision(settings) == head_revision()


def test_command_line_alembic_uses_the_configured_database(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`make migrate` y el arranque automatico trabajan sobre la misma base de datos."""
    from alembic import command
    from alembic.config import Config

    monkeypatch.setenv("SECRET_KEY", settings.secret_key.get_secret_value())
    monkeypatch.setenv("DATABASE_PATH", str(settings.database_path))
    get_settings.cache_clear()
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIR))

    command.upgrade(config, "head")

    get_settings.cache_clear()
    assert _revision(settings) == head_revision()
