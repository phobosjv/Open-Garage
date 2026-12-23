"""El tamano maximo, y lo que se rechaza sin recibir el fichero (DOC-R009)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable

import pytest
from documents_support import (
    DOCUMENTS,
    FORM,
    SETTINGS,
    Json,
    Saved,
    a_pdf,
    assert_refused,
    form_part,
    on_disk,
    upload,
    uploaded,
    url,
)
from fastapi import FastAPI
from fastapi.testclient import TestClient
from identity_support import FakeClock
from starlette.types import Message

from app.config import Settings
from app.container import Container
from app.contexts.identity.domain.account import Account
from app.platform.filestore import FileStore
from app.shared.pagination import Page

SignIn = Callable[..., TestClient]
MIB = 1024**2
GIB = 1024**3


@pytest.fixture
def owner(signed_in: SignIn, paco: Account) -> TestClient:
    return signed_in(paco.username)


@pytest.fixture
def lola(signed_in: SignIn, add_account: Callable[..., Account], paco: Account) -> TestClient:
    """Una cuenta `user` del taller de Paco."""
    add_account(paco.workshop_id, "lola")
    return signed_in("lola")


@pytest.fixture
def admin(signed_in: SignIn, ana: Account) -> TestClient:
    return signed_in(ana.username)


@pytest.fixture
def category(app_container: Container) -> str:
    with app_container.taxonomy_reading() as store:
        return store.categories.list_page(Page(1)).items[0].id


@pytest.mark.parametrize("settings_mb", [200, 5])
def test_until_it_is_changed_it_comes_from_the_installation(
    settings: Settings, request: pytest.FixtureRequest, settings_mb: int
) -> None:
    """AC-118."""
    settings.max_upload_mb = settings_mb
    lola: TestClient = request.getfixturevalue("lola")

    assert lola.get(SETTINGS).json() == {"max_upload_mb": settings_mb}


def test_new_limit_is_for_every_workshop(
    admin: TestClient, lola: TestClient, category: str
) -> None:
    """AC-016: lo que ya estaba guardado no cambia."""
    big = a_pdf("n" * MIB)
    before = upload(lola, category, big).json()

    changed = admin.patch(SETTINGS, json={"max_upload_mb": 1})

    assert (changed.status_code, changed.json()) == (200, {"max_upload_mb": 1})
    for browser in (admin, lola):
        assert browser.get(SETTINGS).json() == {"max_upload_mb": 1}
        # Con los datos que lo acompanan no se nota al anunciarlo: se mide el fichero.
        assert_refused(upload(browser, category, big + b"n"), 413, max_upload_mb=1)
    assert lola.get(url(before, "/file")).content == big
    assert upload(lola, category, a_pdf("n" * (MIB - len(a_pdf(""))))).status_code == 201


def test_only_the_admin_changes_it(
    admin: TestClient,
    owner: TestClient,
    lola: TestClient,
    saved: Saved,
    ana: Account,
    clock: FakeClock,
) -> None:
    """AC-201 y AC-215: se anota sin taller, y solo si cambia."""
    before = saved()
    for browser in (owner, lola):
        assert_refused(browser.patch(SETTINGS, json={"max_upload_mb": 50}), 403)
    assert admin.patch(SETTINGS, json={"max_upload_mb": 200}).status_code == 200
    assert saved() == before

    clock.advance(minutes=1)
    for _ in range(2):
        assert admin.patch(SETTINGS, json={"max_upload_mb": 50}).status_code == 200

    [row] = [each for each in saved()["audit_log"] if each not in before["audit_log"]]
    assert (row.action, row.target_id) == ("document_settings.changed", "max_upload_mb")
    assert (row.actor_account_id, row.workshop_id) == (ana.id, None)
    assert row.occurred_at == clock()


@pytest.mark.parametrize("value", [0, -1, 1_025, None, "muchos"])
def test_impossible_limit_is_refused(admin: TestClient, saved: Saved, value: object) -> None:
    before = saved()

    refused = admin.patch(SETTINGS, json={"max_upload_mb": value})

    assert_refused(refused, 422, fields=["body.max_upload_mb"])
    assert saved() == before


def test_nothing_to_change_is_refused(admin: TestClient) -> None:
    assert_refused(admin.patch(SETTINGS, json={}), 422, fields=["body"])


# --- Lo que se rechaza sin recibirlo


def _start_upload(app: FastAPI, headers: dict[str, str], *messages: Message) -> tuple[int, Json]:
    """Sin pasar por TestClient, que siempre envia la peticion entera."""
    pending, sent = list(messages), list[Message]()

    async def receive() -> Message:
        assert pending, "ha pedido mas de lo que necesitaba"
        return pending.pop(0)

    async def send(message: Message) -> None:
        sent.append(message)

    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "POST",
        "scheme": "https",
        "path": DOCUMENTS,
        "raw_path": DOCUMENTS.encode(),
        "query_string": b"",
        "headers": [(k.lower().encode(), v.encode()) for k, v in (FORM | headers).items()],
        "client": ("127.0.0.1", 1),
        "server": ("testserver", 443),
    }
    asyncio.run(app(scope, receive, send))
    body = b"".join(message.get("body", b"") for message in sent[1:])
    return sent[0]["status"], json.loads(body)["error"]


def _session_of(browser: TestClient) -> dict[str, str]:
    return {"Cookie": f"session={browser.cookies['session']}"}


def test_without_a_session_nothing_is_received(app: FastAPI) -> None:
    """AC-209."""
    status, error = _start_upload(app, {"Content-Length": str(150 * MIB)})

    assert (status, error["code"]) == (401, "unauthenticated")


@pytest.mark.parametrize(
    ("size", "status", "code", "details"),
    [
        (str(300 * MIB), 413, "file_too_large", {"max_upload_mb": 200}),
        (str(201 * MIB + 1), 413, "file_too_large", {"max_upload_mb": 200}),
        (None, 411, "validation_error", {}),
        ("-1", 411, "validation_error", {}),
    ],
)
def test_impossible_upload_is_refused_before_receiving_it(
    app: FastAPI, lola: TestClient, size: str | None, status: int, code: str, details: Json
) -> None:
    """AC-208."""
    announced = {} if size is None else {"Content-Length": size}

    answered, error = _start_upload(app, _session_of(lola) | announced)

    assert (answered, error["code"], error["details"]) == (status, code, details)


def test_disk_shared_with_others_is_never_filled(
    app: FastAPI,
    lola: TestClient,
    saved: Saved,
    settings: Settings,
    category: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AC-210: al acabar quedarian menos de 2 GB. Lo demas sigue funcionando."""
    document, before = uploaded(lola, category, "motor"), saved()
    size = 100 * MIB

    monkeypatch.setattr(FileStore, "free_bytes", lambda _: 2 * GIB + size - 1)
    status, error = _start_upload(app, _session_of(lola) | {"Content-Length": str(size)})

    assert (status, error["code"], error["details"]) == (507, "storage_full", {})
    monkeypatch.setattr(FileStore, "free_bytes", lambda _: 2 * GIB)
    assert_refused(upload(lola, category, a_pdf()), 507)
    assert saved() == before
    assert len(on_disk(settings)) == 1
    assert lola.get(url(document, "/file")).content == a_pdf("motor")

    monkeypatch.setattr(FileStore, "free_bytes", lambda _: 2 * GIB + 10_000)
    assert upload(lola, category, a_pdf()).status_code == 201


def test_cancelled_upload_saves_nothing(
    app: FastAPI, lola: TestClient, saved: Saved, settings: Settings
) -> None:
    """Cerrar la pagina a medias no es un fallo de la aplicacion."""
    before = saved()

    status, error = _start_upload(
        app,
        _session_of(lola) | {"Content-Length": "5000"},
        {"type": "http.request", "body": form_part("file", filename="a.pdf"), "more_body": True},
        {"type": "http.disconnect"},
    )

    assert (status, error["code"]) == (422, "validation_error")
    assert saved() == before
    assert on_disk(settings) == []
