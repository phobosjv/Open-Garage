"""La foto de portada cuando algo falla, a la vez que otra persona y al actualizar (VEH-R009)."""

from __future__ import annotations

import io
import sqlite3
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from PIL import Image
from vehicles_support import a_model, a_unit, add

from app.config import Settings
from app.container import Container
from app.contexts.identity.domain.account import Account
from app.contexts.vehicles.adapters.photos import LocalVehiclePhotos
from app.contexts.vehicles.domain.vehicle_unit import VehicleUnit
from app.platform.db import unit_of_work
from app.platform.filestore import FileStore
from app.platform.migrations import ALEMBIC_DIR, migrate
from app.shared.errors import StorageFullError
from app.shared.principal import Principal, Role

Saved = Callable[[], dict[str, list[sa.Row]]]
GIB = 1024**3


def _photo(colour: str = "red") -> bytes:
    content = io.BytesIO()
    Image.new("RGB", (400, 300), colour).save(content, "JPEG")
    return content.getvalue()


def _on_disk(settings: Settings) -> list[Path]:
    return [path for path in settings.storage_root.rglob("*") if path.is_file()]


@pytest.fixture
def owner(paco: Account) -> Principal:
    return Principal(paco.id, paco.workshop_id, Role.OWNER)


@pytest.fixture
def car(container: Container, no_initial_models: None, owner: Principal) -> VehicleUnit:
    """Un coche archivado, para poder eliminarlo, y con foto."""
    model = a_model()
    car = a_unit(owner.workshop_id, model, is_archived=True)
    add(container.vehicles_transaction, model, car)
    return container.vehicle_photos.put(owner, car.id, _photo()).unit


def _break(container: Container, action: str) -> None:
    with unit_of_work(container.session_factory) as session:
        trigger = f"CREATE TRIGGER averia BEFORE {action} BEGIN SELECT RAISE(ABORT, 'averia'); END"
        session.execute(sa.text(trigger))


def test_two_people_change_it_at_once(
    container: Container,
    settings: Settings,
    owner: Principal,
    car: VehicleUnit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AC-118: las dos fotos llegan al disco antes de que ninguna se anote en el coche."""
    both_saved, save = Barrier(2, timeout=10), LocalVehiclePhotos.save

    def save_and_wait(files: LocalVehiclePhotos, content: bytes) -> str:
        path = save(files, content)
        both_saved.wait()
        return path

    monkeypatch.setattr(LocalVehiclePhotos, "save", save_and_wait)
    with ThreadPoolExecutor(2) as pool:
        put = container.vehicle_photos.put
        changes = [pool.submit(put, owner, car.id, _photo(colour)) for colour in ("blue", "green")]
        paths = {change.result().unit.photo_path for change in changes}

    current = container.vehicle_units.get(owner, car.id).unit.photo_path
    assert current in paths
    assert _on_disk(settings) == [container.vehicle_photos.locate(owner, car.id)]


def test_failed_change_keeps_the_previous_photo(
    container: Container, settings: Settings, owner: Principal, car: VehicleUnit, saved: Saved
) -> None:
    """AC-219: ni se pierde la que habia, ni sobra la nueva."""
    _break(container, "UPDATE ON vehicle_unit")
    before = saved(), _on_disk(settings)

    with pytest.raises(sa.exc.IntegrityError):
        container.vehicle_photos.put(owner, car.id, _photo("blue"))
    with pytest.raises(sa.exc.IntegrityError):
        container.vehicle_photos.remove(owner, car.id)

    assert (saved(), _on_disk(settings)) == before


def test_failed_deletion_of_the_car_keeps_its_photo(
    container: Container, settings: Settings, owner: Principal, car: VehicleUnit, saved: Saved
) -> None:
    """AC-219."""
    _break(container, "INSERT ON audit_log")
    before = saved(), _on_disk(settings)

    with pytest.raises(sa.exc.IntegrityError):
        container.vehicle_units.delete(owner, car.id)

    assert (saved(), _on_disk(settings)) == before


def test_photo_does_not_fill_the_disk(
    container: Container,
    settings: Settings,
    owner: Principal,
    car: VehicleUnit,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AC-219: deben quedar 2 GB libres."""
    photo, before = _photo("blue"), _on_disk(settings)
    monkeypatch.setattr(FileStore, "free_bytes", lambda _: 2 * GIB + len(photo) - 1)

    with pytest.raises(StorageFullError, match="No queda espacio para guardar la foto"):
        container.vehicle_photos.put(owner, car.id, photo)

    assert _on_disk(settings) == before
    monkeypatch.setattr(FileStore, "free_bytes", lambda _: 2 * GIB + len(photo))
    assert container.vehicle_photos.put(owner, car.id, photo).unit.photo_path


def test_two_cars_never_share_a_photo(
    container: Container, owner: Principal, car: VehicleUnit
) -> None:
    """Lo impide la base de datos: borrar un coche dejaria al otro sin la suya."""
    other = a_unit(owner.workshop_id, a_model(), model_id=car.model_id)
    add(container.vehicles_transaction, other)

    with pytest.raises(sa.exc.IntegrityError), container.vehicles_transaction() as store:
        assert car.photo_path is not None
        store.units.update(other.with_photo(car.photo_path))


def test_update_keeps_the_cars_and_can_be_undone(settings: Settings) -> None:
    """Los coches de antes siguen ahi, sin foto. Se escribe con SQL: el codigo ya es el nuevo."""
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    config.set_main_option("sqlalchemy.url", settings.database_url)
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    command.upgrade(config, "0007")
    cars, structure = "SELECT * FROM vehicle_unit", "SELECT name, sql FROM sqlite_master ORDER BY 1"
    with closing(sqlite3.connect(settings.database_path)) as db:
        db.execute("INSERT INTO workshop VALUES ('norte', 'Taller Norte', 1, '2026-12-22')")
        db.execute(
            "INSERT INTO vehicle_unit (id, workshop_id, model_id, alias, is_archived, created_at)"
            " SELECT 'coche', 'norte', id, 'Ibiza', 0, '2026-12-22' FROM vehicle_model LIMIT 1"
        )
        db.commit()
        before = db.execute(cars).fetchall(), db.execute(structure).fetchall()

    migrate(settings)
    with closing(sqlite3.connect(settings.database_path)) as db:
        assert db.execute("SELECT id, photo_path FROM vehicle_unit").fetchall() == [("coche", None)]
    command.downgrade(config, "0007")

    with closing(sqlite3.connect(settings.database_path)) as db:
        assert (db.execute(cars).fetchall(), db.execute(structure).fetchall()) == before
