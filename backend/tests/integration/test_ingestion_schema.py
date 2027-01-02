"""Lo que la base de datos impide por si sola en el texto de los documentos, y su migracion."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from documents_support import NOW, Saved, a_document, add_model, open_garage, save
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.container import Container
from app.contexts.documents.domain.document import Document
from app.contexts.documents.domain.preparation import (
    Engine,
    PageText,
    PreparedText,
    TextOrigin,
    TextSource,
)
from app.platform.db import unit_of_work
from app.platform.migrations import ALEMBIC_DIR
from app.shared.pagination import Page

pytestmark = pytest.mark.usefixtures("no_initial_models")

SOURCE = TextSource(TextOrigin.NATIVE, Engine("pdftotext", "25.03"), NOW)


@pytest.fixture(scope="module")
def migrated_database(catalog_database: Path) -> Path:
    """Con el catalogo de partida: subir de version lo vuelve a poner (ADR-0030)."""
    return catalog_database


@pytest.fixture
def document(container: Container) -> Document:
    """Con una pagina leida y otra que espera al OCR. Hay otro taller, sin documentos."""
    model = add_model(container, "Inventado")
    garage, _ = (open_garage(container, name, model) for name in ("Norte", "Sur"))
    with container.taxonomy_reading() as store:
        category = store.categories.list_page(Page(1)).items[0].id
    document = a_document(garage, category)
    save(container.documents_transaction, document)
    pages = [PageText(position=1, text="Culata", source=SOURCE), PageText(position=2)]
    with container.documents_transaction() as documents:
        documents.preparations.replace(garage.id, document.id, PreparedText(pages=pages))
    return document


@pytest.mark.parametrize(
    ("change", "constraint"),
    [
        ("SET workshop_id = (SELECT id FROM workshop WHERE name = 'Taller Sur')", "FOREIGN KEY"),
        ("SET document_id = 'no-existe'", "FOREIGN KEY"),
        ("SET position = 1", "document_chunk.document_id, document_chunk.position"),
        ("SET position = position - 1", "ck_document_chunk_position"),
        ("SET origin = 'inventado' WHERE position = 1", "ck_document_chunk_origin"),
        ("SET engine = NULL WHERE position = 1", "ck_document_chunk_source"),
        ("SET engine_version = NULL WHERE position = 1", "ck_document_chunk_source"),
        ("SET extracted_at = NULL WHERE position = 1", "ck_document_chunk_source"),
        ("SET origin = 'ocr' WHERE position = 2", "ck_document_chunk_source"),
        ("SET text = 'de nadie' WHERE position = 2", "ck_document_chunk_source"),
        ("SET is_readable = 0 WHERE position = 1", "ck_document_chunk_is_readable"),
        ("SET is_readable = 0 WHERE position = 2", "ck_document_chunk_is_readable"),
    ],
)
def test_database_rejects_the_impossible(
    container: Container, document: Document, change: str, constraint: str
) -> None:
    """AC-212, y los invariantes de la spec, tambien si se escribe por otra via."""
    with (
        pytest.raises(IntegrityError, match=constraint),
        unit_of_work(container.session_factory) as session,
    ):
        session.execute(text(f"UPDATE document_chunk {change}"))


def test_updating_keeps_documents_and_their_jobs(
    container: Container, document: Document, saved: Saved
) -> None:
    """AC-011. Volver atras quita el texto, que se puede volver a sacar (DATA-R010)."""
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    config.set_main_option("sqlalchemy.url", container.settings.database_url)
    before = saved()
    container.engine.dispose()

    command.downgrade(config, "0009")
    with closing(sqlite3.connect(container.settings.database_path)) as db:
        names = {name for (name,) in db.execute("SELECT name FROM sqlite_master")}
    command.upgrade(config, "head")

    assert not names & {"document_chunk", "document_preparation", "uq_document_workshop_id_id"}
    empty: dict[str, object] = {"document_chunk": [], "document_preparation": []}
    assert saved() == {**before, **empty}
