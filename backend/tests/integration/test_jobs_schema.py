"""Lo que la base de datos impide por si sola en la cola, y su migracion."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import timedelta

import pytest
from alembic import command
from alembic.config import Config
from documents_support import NOW, Garage, a_document, add_model, open_garage, save
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.container import Container
from app.contexts.documents.domain.document import Document
from app.contexts.jobs.domain.job import Job, JobKind, JobPriority, JobState
from app.platform.db import unit_of_work
from app.platform.migrations import ALEMBIC_DIR
from app.shared.pagination import Page


@pytest.fixture
def garage(container: Container, no_initial_models: None) -> Garage:
    return open_garage(container, "Norte", add_model(container, "Inventado"))


@pytest.fixture
def documents(container: Container, garage: Garage) -> list[Document]:
    """Uno en la papelera, otro compartido y otro privado, del mas antiguo al mas reciente."""
    with container.taxonomy_reading() as store:
        category = store.categories.list_page(Page(1)).items[0].id
    states = [{"is_trashed": True}, {"is_shared": True}, {}]
    items = [
        replace(
            a_document(garage, category, f"numero {day}"), created_at=NOW + timedelta(day), **state
        )
        for day, state in enumerate(states)
    ]
    save(container.documents_transaction, *reversed(items))
    return items


@pytest.fixture
def alembic_config(container: Container) -> Config:
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    config.set_main_option("sqlalchemy.url", container.settings.database_url)
    return config


@pytest.mark.parametrize(
    ("change", "constraint"),
    [
        ("UPDATE job SET state = 'running'", "job.state"),
        ("UPDATE job SET state = 'perdido'", "ck_job_state"),
        ("UPDATE job SET attempts = 5", "ck_job_attempts"),
        ("UPDATE job SET state = 'failed'", "ck_job_failed_reason"),
        ("UPDATE job SET document_id = 'no-existe'", "FOREIGN KEY|UNIQUE"),
        (
            "INSERT INTO job SELECT 'otro', document_id, kind, state, 0, 0, NULL, due_at, "
            "created_at, NULL, NULL FROM job",
            "job.document_id, job.kind",
        ),
    ],
)
def test_database_rejects_the_impossible(
    container: Container, documents: list[Document], change: str, constraint: str
) -> None:
    """AC-110, y los invariantes de la spec, tambien si se escribe por otra via."""
    with container.jobs_transaction() as store:
        for document in documents:
            store.jobs.enqueue(JobKind.PREPARE_DOCUMENT, document.id, JobPriority.NEW, NOW)

    with (
        pytest.raises(IntegrityError, match=constraint),
        unit_of_work(container.session_factory) as session,
    ):
        session.execute(text(change))


def test_existing_documents_enter_the_queue_when_updating(
    container: Container, garage: Garage, documents: list[Document], alembic_config: Config
) -> None:
    """AC-006. Por antiguedad, y detras de lo que se suba despues."""
    container.engine.dispose()

    command.downgrade(alembic_config, "0008")
    with closing(sqlite3.connect(container.settings.database_path)) as db:
        names = {name for (name,) in db.execute("SELECT name FROM sqlite_master")}
        kept = {row for (row,) in db.execute("SELECT id FROM document")}
    command.upgrade(alembic_config, "head")

    assert not {name for name in names if "job" in name}
    assert kept == {document.id for document in documents}
    taken: list[Job] = []
    with container.jobs_transaction() as store:
        while job := store.jobs.take_next(list(JobKind), NOW + timedelta(days=9)):
            taken.append(job)
            store.jobs.save(job.done(NOW))
    assert [job.document_id for job in taken] == [document.id for document in documents]
    assert {(job.priority, job.attempts, job.state) for job in taken} == {
        (JobPriority.BULK, 1, JobState.RUNNING)
    }
    with container.documents_reading() as store:
        assert [store.documents.get(garage.id, each.id) for each in documents] == documents
