"""Lo que ocurre en la cola al subir, borrar y eliminar documentos, por HTTP."""

from __future__ import annotations

from collections.abc import Callable

import pytest
import sqlalchemy as sa
from documents_support import Saved, a_pdf, on_disk, upload, uploaded, url
from fastapi.testclient import TestClient
from identity_support import NOW

from app.config import Settings
from app.container import Container
from app.contexts.identity.domain.account import Account
from app.contexts.jobs.adapters.repositories import SqlJobRepository
from app.contexts.jobs.adapters.tables import JobRow
from app.contexts.jobs.domain.job import Job, JobKind
from app.shared.pagination import Page

pytestmark = pytest.mark.usefixtures("no_initial_models")

SignIn = Callable[..., TestClient]


@pytest.fixture
def owner(signed_in: SignIn, paco: Account) -> TestClient:
    return signed_in(paco.username)


@pytest.fixture
def admin(signed_in: SignIn, ana: Account) -> TestClient:
    """De otro taller."""
    return signed_in(ana.username)


@pytest.fixture
def lola(signed_in: SignIn, add_account: Callable[..., Account], paco: Account) -> TestClient:
    """Una cuenta `user` del taller de Paco."""
    add_account(paco.workshop_id, "lola")
    return signed_in("lola")


@pytest.fixture
def category(app_container: Container) -> str:
    with app_container.taxonomy_reading() as store:
        return store.categories.list_page(Page(1)).items[0].id


def queued(container: Container) -> list[tuple[str, str, int, int]]:
    """Documento, estado, prioridad e intentos de cada trabajo."""
    job = JobRow
    query = sa.select(job.document_id, job.state, job.priority, job.attempts)
    with container.session_factory() as session:
        return [tuple(row) for row in session.execute(query.order_by(job.document_id))]  # type: ignore[misc]


def take(container: Container) -> Job | None:
    with container.jobs_transaction() as store:
        return store.jobs.take_next(list(JobKind), NOW)


@pytest.mark.parametrize("role", ["lola", "owner", "admin"])
def test_uploaded_document_enters_the_queue(
    request: pytest.FixtureRequest, app_container: Container, category: str, role: str
) -> None:
    """AC-001."""
    browser: TestClient = request.getfixturevalue(role)

    document = uploaded(browser, category)

    assert queued(app_container) == [(document["id"], "pending", 0, 0)]
    assert browser.get(url(document)).json() == document
    assert browser.get(url(document, "/file")).content == a_pdf()
    job = take(app_container)
    assert job is not None
    assert (job.created_at, job.due_at) == (NOW, NOW)


def test_same_file_in_two_workshops_is_prepared_twice(
    owner: TestClient, admin: TestClient, app_container: Container, category: str
) -> None:
    """AC-106. Si no, el segundo sabria que otro ya lo tenia (WKS-R004)."""
    first = uploaded(owner, category)
    job = take(app_container)
    assert job is not None
    with app_container.jobs_transaction() as store:
        store.jobs.save(job.done(NOW))

    second = uploaded(admin, category)

    expected = [(first["id"], "done", 0, 1), (second["id"], "pending", 0, 0)]
    assert queued(app_container) == sorted(expected)  # type: ignore[type-var]


def test_document_in_the_trash_stays_in_the_queue(
    owner: TestClient, app_container: Container, category: str
) -> None:
    """AC-104."""
    document = uploaded(owner, category)

    assert owner.patch(url(document), json={"is_trashed": True}).status_code == 200

    job = take(app_container)
    assert job is not None
    assert job.document_id == document["id"]


def test_deleted_documents_leave_the_queue(
    owner: TestClient, app_container: Container, category: str
) -> None:
    """AC-105. Tambien el que se esta preparando."""
    running, waiting, kept = (uploaded(owner, category, name) for name in ("uno", "dos", "tres"))
    with app_container.jobs_transaction() as store:
        store.jobs.take_next(list(JobKind), NOW)

    for document in (running, waiting):
        assert owner.patch(url(document), json={"is_trashed": True}).status_code == 200
        assert owner.delete(url(document)).status_code == 204

    assert [document_id for document_id, *_ in queued(app_container)] == [kept["id"]]


def test_rejected_upload_does_not_touch_the_queue(
    owner: TestClient, category: str, saved: Saved
) -> None:
    """AC-208."""
    uploaded(owner, category)
    before = saved()

    assert upload(owner, category, a_pdf()).status_code == 409
    assert upload(owner, category, b"MZ programa", "programa.exe").status_code == 422

    assert saved() == before


def test_document_is_not_saved_without_its_job(
    owner: TestClient,
    settings: Settings,
    category: str,
    saved: Saved,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AC-207."""

    def fail(*_: object) -> None:
        raise RuntimeError("fallo simulado")

    before = saved()
    monkeypatch.setattr(SqlJobRepository, "enqueue", fail)

    assert upload(owner, category, a_pdf()).status_code == 500

    assert saved() == before
    assert on_disk(settings) == []
