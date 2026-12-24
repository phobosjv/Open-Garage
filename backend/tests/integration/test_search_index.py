"""El indice coincide siempre con lo guardado (SEA-R010, ADR-0020)."""

from __future__ import annotations

import sqlite3
from contextlib import closing

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from documents_support import Json, url
from fastapi.testclient import TestClient
from search_support import (
    INDEXES,
    SOURCE,
    annotate,
    assert_index_is_right,
    inside,
    shelved,
    titles,
    write_pages,
)

from app.cli import main
from app.container import Container
from app.contexts.documents.domain.preparation import PageText
from app.platform.db import unit_of_work
from app.platform.migrations import ALEMBIC_DIR

pytestmark = pytest.mark.usefixtures("no_initial_models")

EVERYTHING = ("volante", "bobina", "arandela")


@pytest.fixture
def document(app_container: Container, owner: TestClient, category: str) -> Json:
    """Con una palabra en cada sitio."""
    document = shelved(owner, category, "Volante", description="Descripción inventada")
    write_pages(app_container, document, "Una bobina", "", "Otra página")
    annotate(owner, document, "Una arandela", 2)
    return document


def _found(browser: TestClient) -> list[list[object]]:
    return [titles(browser, text, in_text=True) for text in EVERYTHING]


def _run(container: Container, *statements: str) -> None:
    with unit_of_work(container.session_factory) as session:
        for statement in statements:
            session.execute(sa.text(statement))


def _entries(container: Container) -> list[int]:
    """Las que hay dentro de cada indice, sin pasar por la tabla de la que salen."""
    with container.session_factory() as session:
        return [
            session.scalar(sa.text(f"SELECT count(*) FROM {name}_docsize")) or 0 for name in INDEXES
        ]


def test_index_follows_every_change(
    app_container: Container, owner: TestClient, document: Json, category: str
) -> None:
    """AC-108, AC-110 y AC-111."""
    assert_index_is_right(app_container)
    other = shelved(owner, category, "Otro")
    write_pages(app_container, other, "Un rodamiento", "Un retén")
    note = annotate(owner, other, "Una junta")
    assert_index_is_right(app_container)

    write_pages(app_container, other, "Solo un tornillo")
    assert titles(owner, "rodamiento", in_text=True) == []
    with app_container.documents_transaction() as store:
        found = store.preparations.find(str(other["id"]))
        assert found is not None
        page = PageText(position=1, text="Una correa", source=SOURCE)
        assert store.preparations.save_page(found.workshop_id, found.id, page)
    assert titles(owner, "correa", in_text=True) == ["Otro"]
    assert titles(owner, "tornillo", in_text=True) == []
    assert owner.patch(url(other), json={"kind": "guide"}).status_code == 200
    assert owner.patch(url(other), json={"description": "Una biela"}).status_code == 200
    changed = {"text": "Una junta", "page": 3}
    assert owner.patch(url(other, f"/annotations/{note['id']}"), json=changed).status_code == 200
    assert_index_is_right(app_container)
    assert _found(owner) == [["Volante"]] * 3


def test_deleted_document_leaves_nothing_in_the_index(
    app_container: Container, owner: TestClient, document: Json, category: str
) -> None:
    """AC-110."""
    write_pages(app_container, shelved(owner, category, "Queda"), "Una bobina")
    assert _entries(app_container) == [4, 2, 1]

    assert owner.patch(url(document), json={"is_trashed": True}).status_code == 200
    assert owner.delete(url(document)).status_code == 204

    assert _entries(app_container) == [1, 1, 0]
    assert_index_is_right(app_container)
    assert _found(owner) == [[], ["Queda"], []]


def test_deleted_note_leaves_no_words_behind(
    app_container: Container, owner: TestClient, category: str
) -> None:
    """ADR-0020: en el fichero tampoco. En las paginas, lo que pueda quedar no se lee."""
    document = shelved(owner, category, "Uno")
    note = annotate(owner, document, "Palabrarara")
    annotate(owner, document, "Otra cosa")
    assert owner.delete(url(document, f"/annotations/{note['id']}")).status_code == 204

    with app_container.session_factory() as session:
        blocks = session.scalars(sa.text("SELECT block FROM annotation_index_data")).all()
    assert not any(b"palabrarara" in block for block in blocks)


def test_searching_does_not_read_every_page(
    app_container: Container, owner: TestClient, document: Json
) -> None:
    """AC-401. Con miles de paginas, leerlas todas tardaria diez veces mas."""
    with app_container.session_factory() as session:
        engine = session.get_bind()
        made: list[tuple[str, object]] = []

        @sa.event.listens_for(engine, "before_cursor_execute")
        def _remember(*call: object) -> None:
            made.append((str(call[2]), call[3]))

        assert titles(owner, "bobina", in_text=True) == ["Volante"]
        inside_pages = [each for each in made if "document_text_index MATCH" in each[0]]
        plans = [
            step[3]
            for statement, values in inside_pages
            for step in session.connection().exec_driver_sql(
                f"EXPLAIN QUERY PLAN {statement}",
                values,  # type: ignore[arg-type]
            )
        ]

    of_pages = [step for step in plans if "document_chunk" in step]
    assert len(of_pages) == len(inside_pages) == 2
    assert all("USING COVERING INDEX" in step for step in of_pages)


def test_failed_change_leaves_the_index_as_it_was(
    app_container: Container, owner: TestClient, document: Json
) -> None:
    """AC-208."""

    class SomethingFailedError(Exception): ...

    with pytest.raises(SomethingFailedError), app_container.documents_transaction() as store:
        found = store.preparations.find(str(document["id"]))
        assert found is not None
        page = PageText(position=1, text="", source=None)
        assert store.preparations.save_page(found.workshop_id, found.id, page)
        store.documents.update(found.changed({"title": "Cambiado"}))
        raise SomethingFailedError

    assert _found(owner) == [["Volante"]] * 3
    assert_index_is_right(app_container)


@pytest.mark.usefixtures("document")
def test_compacting_the_database_does_not_break_the_index(
    app_container: Container, owner: TestClient, category: str
) -> None:
    """SQLite puede volver a numerar las filas de un documento, pero no las de sus paginas."""
    deleted = shelved(owner, category, "Fuera")
    shelved(owner, category, "Queda")
    assert owner.patch(url(deleted), json={"is_trashed": True}).status_code == 200
    assert owner.delete(url(deleted)).status_code == 204
    app_container.engine.dispose()
    with closing(sqlite3.connect(app_container.settings.database_path)) as db:
        db.execute("VACUUM")

    assert_index_is_right(app_container)
    assert _found(owner) == [["Volante"]] * 3
    assert titles(owner, "queda") == ["Queda"]


@pytest.mark.usefixtures("document")
@pytest.mark.parametrize(
    "damage",
    [
        [
            "INSERT INTO document_text_index(document_text_index) VALUES ('delete-all')",
            "DELETE FROM document_details_index",
            "DELETE FROM annotation_index",
        ],
        [f"DELETE FROM {name}_data" for name in INDEXES],
        [f"UPDATE {name}_data SET block = x'00'" for name in INDEXES],
    ],
    ids=["empty", "missing", "damaged"],
)
def test_index_can_be_created_again(
    app_container: Container,
    owner: TestClient,
    capsys: pytest.CaptureFixture[str],
    damage: list[str],
) -> None:
    """AC-012, tambien si el indice esta estropeado."""
    expected = inside(owner, "bobina volante"), _found(owner)
    _run(app_container, *damage)

    assert main(["rebuild-search-index"], app_container) == 0

    screen = capsys.readouterr()
    assert "Listo. El índice de búsqueda está al día." in screen.out
    assert "olante" not in screen.out + screen.err
    assert (inside(owner, "bobina volante"), _found(owner)) == expected
    assert_index_is_right(app_container)


@pytest.mark.usefixtures("document")
def test_what_was_there_before_updating_is_found(
    app_container: Container, owner: TestClient
) -> None:
    """AC-011. Volver atras quita el indice, y nada mas."""
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    config.set_main_option("sqlalchemy.url", app_container.settings.database_url)
    app_container.engine.dispose()

    command.downgrade(config, "0010")
    with closing(sqlite3.connect(app_container.settings.database_path)) as db:
        query = "SELECT name FROM sqlite_master WHERE type = 'trigger' OR name LIKE '%_index%'"
        left = db.execute(query).fetchall()
    command.upgrade(config, "head")

    assert [name for (name,) in left if not name.startswith("sqlite_")] == []
    assert _found(owner) == [["Volante"]] * 3
    assert_index_is_right(app_container)
