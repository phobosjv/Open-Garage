"""Como va cada documento, y volver a intentarlo, por HTTP."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from documents_support import (
    DOCUMENTS,
    Json,
    Saved,
    a_pdf,
    assert_refused,
    uploaded,
    url,
)
from fastapi.testclient import TestClient
from identity_support import NOW, FakeClock, SpyHasher
from jobs_support import HOPELESS, TRANSIENT, FakeHandler, NewRunner, UploadOne, job_of

from app.container import Container
from app.contexts.documents.domain.preparation import (
    Engine,
    PageText,
    PreparedText,
    TextOrigin,
    TextSource,
)
from app.contexts.identity.domain.account import Account
from app.contexts.jobs.domain.job import JobKind, JobPriority
from app.main import create_app

pytestmark = pytest.mark.usefixtures("no_initial_models")

SignIn = Callable[..., TestClient]
SOURCE = TextSource(TextOrigin.NATIVE, Engine("pdftotext", "25.03"), NOW)
PENDING: Json = {
    "state": "pending",
    "reason": None,
    "has_text": False,
    "is_partial": False,
    "has_pdf": False,
}


@pytest.fixture
def lola(signed_in: SignIn, add_account: Callable[..., Account], paco: Account) -> TestClient:
    """Una cuenta `user` del taller de Paco."""
    add_account(paco.workshop_id, "lola")
    return signed_in("lola")


@pytest.fixture
def admin(signed_in: SignIn, ana: Account) -> TestClient:
    """De otro taller."""
    return signed_in(ana.username)


def preparation(browser: TestClient, document: Json) -> object:
    """La misma en el documento y en la lista."""
    alone = browser.get(url(document))
    assert alone.status_code == 200, alone.text
    [listed] = [
        each for each in browser.get(DOCUMENTS).json()["items"] if each["id"] == document["id"]
    ]
    assert listed == alone.json()
    return alone.json()["preparation"]


def store_text(container: Container, workshop_id: str, document: Json, **data: bool) -> None:
    pages = [PageText(position=1, text="Culata", source=SOURCE), PageText(position=2)]
    with container.documents_transaction() as store:
        result = PreparedText(pages=pages, **data)
        assert store.preparations.replace(workshop_id, str(document["id"]), result)


def share(browser: TestClient, document: Json) -> None:
    assert browser.put(url(document, "/sharing")).status_code == 204


# --- Como va


def test_document_tells_how_it_is_going(
    owner: TestClient, runner_with: NewRunner, upload_one: UploadOne
) -> None:
    """AC-009. Dos a la vez: la lista no mezcla lo de uno con lo de otro."""
    first, second = upload_one("uno"), upload_one("dos")
    assert first["preparation"] == second["preparation"] == PENDING

    runner_with(FakeHandler()).run_next()

    assert preparation(owner, first) == {**PENDING, "state": "ready"}
    assert preparation(owner, second) == PENDING


def test_document_tells_why_it_failed(
    owner: TestClient, runner_with: NewRunner, upload_one: UploadOne
) -> None:
    """Pendiente con un motivo: se volvera a intentar solo."""
    document = upload_one("uno")
    runner = runner_with(FakeHandler(TRANSIENT))

    runner.run_next()

    assert preparation(owner, document) == {**PENDING, "reason": "unexpected_error"}


def test_document_is_available_however_it_goes(
    owner: TestClient, runner_with: NewRunner, upload_one: UploadOne
) -> None:
    """AC-101."""
    broken, waiting = upload_one("uno"), upload_one("dos")
    runner_with(FakeHandler(HOPELESS)).run_next()

    assert preparation(owner, broken) == {
        **PENDING,
        "state": "failed",
        "reason": "unexpected_error",
    }
    for document, content in ((broken, "uno"), (waiting, "dos")):
        assert owner.get(url(document, "/file")).content == a_pdf(content)


@pytest.mark.parametrize(("ocr_enabled", "state"), [(True, "pending"), (False, "ready")])
def test_scanned_document_waits_only_if_there_is_ocr(
    app_container: Container,
    clock: FakeClock,
    hasher: SpyHasher,
    paco: Account,
    runner_with: NewRunner,
    upload_one: UploadOne,
    ocr_enabled: bool,
    state: str,
) -> None:
    """AC-009 y AC-302: desactivado, termina y avisa de que le falta texto."""
    document = upload_one("uno")
    runner_with(FakeHandler()).run_next()
    store_text(app_container, paco.workshop_id, document)
    with app_container.jobs_transaction() as store:
        kind = JobKind.READ_SCANNED_PAGES
        store.jobs.enqueue(kind, str(document["id"]), JobPriority.SLOW, clock())
    settings = app_container.settings.model_copy(update={"ocr_enabled": ocr_enabled})
    container = Container(settings, clock, hasher)
    browser = TestClient(create_app(container=container), base_url="https://testserver")
    session = {"username": paco.username, "password": "una frase larga inventada"}
    assert browser.post("/api/v1/sessions", json=session).status_code == 201

    found = preparation(browser, document)

    container.engine.dispose()
    assert found == {**PENDING, "state": state, "has_text": True, "is_partial": not ocr_enabled}


def test_correcting_a_document_does_not_change_how_it_goes(
    owner: TestClient, runner_with: NewRunner, upload_one: UploadOne
) -> None:
    document = upload_one("uno")
    runner_with(FakeHandler()).run_next()

    changed = owner.patch(url(document), json={"title": "Otro"}).json()

    assert changed["preparation"] == {**PENDING, "state": "ready"}


def test_shared_document_shows_it_to_everyone(
    app_container: Container,
    owner: TestClient,
    admin: TestClient,
    paco: Account,
    upload_one: UploadOne,
) -> None:
    """AC-116."""
    document = upload_one("uno")
    store_text(app_container, paco.workshop_id, document, has_pdf=True)
    share(owner, document)

    assert preparation(admin, document) == {**PENDING, "has_text": True, "has_pdf": True}
    assert preparation(admin, document) == preparation(owner, document)


# --- Volver a intentarlo


def test_anyone_in_the_workshop_retries(
    app_container: Container,
    lola: TestClient,
    runner_with: NewRunner,
    upload_one: UploadOne,
) -> None:
    """AC-010."""
    document = upload_one("uno")
    handler = FakeHandler(HOPELESS)
    runner_with(handler).run_next()

    retried = lola.post(url(document, "/retries"))

    assert retried.status_code == 200
    assert retried.json() == document
    assert job_of(app_container, document) == {"state": "pending", "attempts": 0, "reason": None}
    assert runner_with(handler).run_next() is True
    assert handler.documents == [document["id"]] * 2


def test_retrying_what_did_not_fail_changes_nothing(
    owner: TestClient, runner_with: NewRunner, upload_one: UploadOne, saved: Saved
) -> None:
    """AC-211."""
    ready, waiting = upload_one("uno"), upload_one("dos")
    runner_with(FakeHandler()).run_next()
    before = saved()

    states = [
        owner.post(url(document, "/retries")).json()["preparation"]["state"]
        for document in (ready, waiting)
    ]

    assert states == ["ready", "pending"]
    assert saved() == before


def test_only_its_workshop_retries(
    new_browser: Callable[[], TestClient],
    owner: TestClient,
    admin: TestClient,
    category: str,
    runner_with: NewRunner,
    saved: Saved,
) -> None:
    """AC-210: tampoco el `admin`, si es de otro taller."""
    shared, private = (uploaded(owner, category, name) for name in ("uno", "dos"))
    runner = runner_with(FakeHandler(HOPELESS, HOPELESS))
    assert runner.run_next()
    assert runner.run_next()
    share(owner, shared)
    before = saved()

    assert_refused(admin.post(url(shared, "/retries")), 403)
    assert_refused(admin.post(url(private, "/retries")), 404)
    assert_refused(admin.post(f"{DOCUMENTS}/no-existe/retries"), 404)
    assert new_browser().post(url(shared, "/retries")).status_code == 401

    assert saved() == before
