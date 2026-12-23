"""Lo que la base de datos impide por si sola, y la migracion de los documentos."""

from __future__ import annotations

import sqlite3
from contextlib import closing

import pytest
from alembic import command
from alembic.config import Config
from documents_support import Garage, a_document, add_model, open_garage, save
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.container import Container
from app.contexts.documents.domain.document import Document
from app.platform.db import unit_of_work
from app.platform.migrations import ALEMBIC_DIR
from app.shared.pagination import Page


@pytest.fixture
def garage(container: Container, no_initial_models: None) -> Garage:
    return open_garage(container, "Norte", add_model(container, "Inventado"))


@pytest.fixture
def document(container: Container, garage: Garage) -> Document:
    with container.taxonomy_reading() as store:
        category = store.categories.list_page(Page(1)).items[0]
    document = a_document(garage, category.id)
    save(container.documents_transaction, document)
    return document


@pytest.mark.parametrize(
    ("change", "constraint"),
    [
        ("UPDATE document SET is_shared = 1, is_trashed = 1", "ck_document_shared_or_trashed"),
        ("UPDATE document SET kind = 'novela'", "ck_document_kind"),
        ("UPDATE stored_file SET format = 'exe'", "ck_stored_file_format"),
        ("DELETE FROM stored_file", "FOREIGN KEY"),
        ("INSERT INTO document_settings VALUES (2, 50)", "ck_document_settings_single_row"),
        ("INSERT INTO document_settings VALUES (1, 1025)", "ck_document_settings_max_upload_mb"),
    ],
)
def test_database_rejects_the_impossible(
    container: Container, document: Document, change: str, constraint: str
) -> None:
    """Los invariantes de la spec, tambien si se escribe por otra via."""
    with (
        pytest.raises(IntegrityError, match=constraint),
        unit_of_work(container.session_factory) as session,
    ):
        session.execute(text(change))


@pytest.mark.usefixtures("document")
def test_migration_can_be_undone_without_losing_cars(container: Container, garage: Garage) -> None:
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    config.set_main_option("sqlalchemy.url", container.settings.database_url)
    container.engine.dispose()

    command.downgrade(config, "0006")
    with closing(sqlite3.connect(container.settings.database_path)) as db:
        names = {name for (name,) in db.execute("SELECT name FROM sqlite_master")}
        cars = {car for (car,) in db.execute("SELECT id FROM vehicle_unit")}
    command.upgrade(config, "head")

    assert not {"document", "stored_file", "annotation", "uq_vehicle_unit_workshop_id_id"} & names
    assert cars == {garage.red, garage.blue}
    with container.vehicles_reading() as store:
        assert store.units.get(garage.id, garage.red) is not None
