"""Lo que ve y puede hacer el `admin` con la cola, por HTTP."""

from __future__ import annotations

from collections.abc import Callable

import pytest
import sqlalchemy as sa
from documents_support import Json, Saved, assert_refused, uploaded
from fastapi.testclient import TestClient
from identity_support import NOW, FakeClock

from app.container import Container
from app.contexts.identity.domain.account import Account
from app.contexts.jobs.domain.job import FailureReason, Job, JobKind
from app.shared.errors import PermissionDeniedError
from app.shared.principal import Principal, Role

pytestmark = pytest.mark.usefixtures("no_initial_models")

SUMMARY = "/api/v1/jobs/summary"
RETRIES = "/api/v1/jobs/retries"

SignIn = Callable[..., TestClient]
EMPTY = {"pending": 0, "running": 0, "done": 0, "failed": 0, "failures": []}


@pytest.fixture
def lola(signed_in: SignIn, add_account: Callable[..., Account], paco: Account) -> TestClient:
    """Una cuenta `user` del taller de Paco."""
    add_account(paco.workshop_id, "lola")
    return signed_in("lola")


@pytest.fixture
def admin(signed_in: SignIn, ana: Account) -> TestClient:
    """De otro taller."""
    return signed_in(ana.username)


def finish(container: Container, after: Callable[[Job], Job]) -> None:
    """Lo que haria el worker con el siguiente trabajo."""
    with container.jobs_transaction() as store:
        job = store.jobs.take_next(list(JobKind), NOW)
        assert job is not None
        store.jobs.save(after(job))


def fail(container: Container, reason: FailureReason) -> None:
    finish(container, lambda job: job.failed(reason, NOW, can_retry=False))


@pytest.fixture
def queue(
    app_container: Container, owner: TestClient, admin: TestClient, category: str
) -> list[Json]:
    """De los dos talleres: tres fallidos, uno hecho, uno en curso y uno pendiente."""
    documents = [
        uploaded(browser, category, f"{index}-{taller}")
        for index in range(3)
        for taller, browser in (("sur", owner), ("norte", admin))
    ]
    fail(app_container, FailureReason.INTERRUPTED)
    fail(app_container, FailureReason.UNEXPECTED_ERROR)
    fail(app_container, FailureReason.UNEXPECTED_ERROR)
    finish(app_container, lambda job: job.done(NOW))
    finish(app_container, lambda job: job)
    return documents


def test_admin_sees_how_many_and_why(admin: TestClient, queue: list[Json]) -> None:
    """AC-004."""
    response = admin.get(SUMMARY)

    assert response.status_code == 200
    assert response.json() == {
        "pending": 1,
        "running": 1,
        "done": 1,
        "failed": 3,
        "failures": [
            {"reason": "unexpected_error", "count": 2},
            {"reason": "interrupted", "count": 1},
        ],
    }


def test_empty_queue_is_all_zeros(admin: TestClient, saved: Saved) -> None:
    """AC-108, y AC-211: si no hay nada que reintentar, no se anota."""
    before = saved()

    assert admin.get(SUMMARY).json() == EMPTY
    retried = admin.post(RETRIES)

    assert (retried.status_code, retried.json()) == (200, EMPTY)
    assert saved() == before


def test_failed_jobs_go_back_to_the_queue(
    admin: TestClient, app_container: Container, queue: list[Json]
) -> None:
    """AC-005. Son de los dos talleres."""
    response = admin.post(RETRIES)

    assert response.status_code == 200
    assert response.json() == {
        "pending": 4,
        "running": 1,
        "done": 1,
        "failed": 0,
        "failures": [],
    }
    assert admin.get(SUMMARY).json() == response.json()


def test_only_the_admin_uses_the_queue(
    owner: TestClient,
    lola: TestClient,
    new_browser: Callable[[], TestClient],
    queue: list[Json],
    saved: Saved,
) -> None:
    """AC-209."""
    before = saved()

    for browser in (owner, lola):
        assert_refused(browser.get(SUMMARY), 403)
        assert_refused(browser.post(RETRIES), 403)
    assert new_browser().get(SUMMARY).status_code == 401
    assert new_browser().post(RETRIES).status_code == 401

    assert saved() == before


@pytest.mark.parametrize("role", [Role.OWNER, Role.USER])
def test_role_is_checked_without_the_routes_too(
    app_container: Container, paco: Account, saved: Saved, role: Role
) -> None:
    """AC-209: aunque una ruta futura se olvidara de comprobarlo."""
    before = saved()
    actor = Principal(paco.id, paco.workshop_id, role)

    for action in (app_container.queue.summary, app_container.queue.retry_failed):
        with pytest.raises(PermissionDeniedError):
            action(actor)

    assert saved() == before


def test_queue_does_not_say_whose_the_jobs_are(
    admin: TestClient, queue: list[Json], paco: Account, ana: Account
) -> None:
    """AC-210."""
    answers = admin.get(SUMMARY).text + admin.post(RETRIES).text

    private = [paco.workshop_id, ana.workshop_id, "Frenos", ".pdf", "sur", "norte"]
    private += [str(document["id"]) for document in queue]
    assert [value for value in private if value in answers] == []


def test_retrying_is_recorded_once(
    admin: TestClient,
    app_container: Container,
    queue: list[Json],
    ana: Account,
    clock: FakeClock,
) -> None:
    """AC-211."""
    clock.advance(minutes=1)
    for _ in range(2):
        assert admin.post(RETRIES).status_code == 200

    query = sa.text("SELECT actor_account_id, workshop_id FROM audit_log WHERE action = :action")
    with app_container.session_factory() as session:
        found = session.execute(query, {"action": "jobs.retried"}).all()
    assert [tuple(row) for row in found] == [(ana.id, None)]
