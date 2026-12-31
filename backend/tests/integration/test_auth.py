"""Lo que se exige a las rutas de todos los modulos (SEC-R005, IDN-R012)."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import asdict, replace
from datetime import timedelta
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI, Response
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient
from identity_support import NEW_PASSWORD, NOW, PASSWORD, FakeClock

from app.config import Settings
from app.container import Container
from app.contexts.identity.adapters.access_routes import protected_router
from app.contexts.identity.domain.account import Account
from app.contexts.identity.ports.repositories import IdentityTransaction
from app.main import create_app
from app.platform.auth import current_principal
from app.shared.errors import NotFoundError
from app.shared.principal import Principal

PUBLIC = {
    ("POST", "/api/v1/sessions"),
    ("GET", "/health"),
    ("GET", "/health/ready"),
    # El nombre y el logo se ven antes de entrar (ADR-0026).
    ("GET", "/api/v1/installation"),
    ("GET", "/api/v1/installation/logo"),
    ("GET", "/api/v1/installation/icon"),
}
CREDENTIALS = {"username": "paco", "password": PASSWORD}


@pytest.fixture
def browser(
    app: FastAPI, app_container: Container, new_browser: Callable[[], TestClient]
) -> TestClient:
    """Con unas rutas como las que tendran los demas modulos."""
    router = protected_router(app_container.access)

    @router.get("/api/v1/probe")
    def data(principal: Annotated[Principal, Depends(current_principal)]) -> dict[str, str]:
        return asdict(principal)

    @router.get("/api/v1/probe/file")
    def file() -> Response:
        return Response(b"contenido", headers={"Cache-Control": "private, max-age=60"})

    @router.get("/api/v1/probe/missing")
    def missing() -> None:
        raise NotFoundError("m")

    @router.get("/api/v1/probe/broken")
    def broken() -> None:
        raise RuntimeError("detalle interno")

    app.include_router(router)
    return new_browser()


def test_every_route_requires_a_session(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-202. Si falla con una ruta nueva, hay que colgarla de `protected_router`."""
    app = create_app(settings.model_copy(update={"app_env": "production"}))
    client = TestClient(app)
    routes = {(m, r.path) for r in iter_route_contexts(app.routes) for m in r.methods or ()}

    answers = {
        (method, path): client.request(method, re.sub(r"{\w+}", "1", path or ""))
        for method, path in routes
    }

    closed = {route for route, answer in answers.items() if answer.status_code == 401}
    assert routes - closed == PUBLIC
    assert closed
    message = "Tu sesión ha terminado. Vuelve a entrar."
    error = {"code": "unauthenticated", "message": message, "details": {}}
    assert [answers[route].json() for route in closed] == [{"error": error}] * len(closed)
    # El registro anota la plantilla completa. Con el prefijo puesto en otro sitio, no.
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    logged = {(line["method"], line["route"]) for line in lines if line["event"] == "http_request"}
    assert logged == routes


def test_route_outside_the_protected_router_does_not_work(
    app: FastAPI, new_browser: Callable[[], TestClient]
) -> None:
    """Quien pide `current_principal` sin exigir sesion recibe un error, no a nadie."""

    @app.get("/api/v1/forgotten")
    def forgotten(principal: Annotated[Principal, Depends(current_principal)]) -> dict[str, str]:
        return asdict(principal)

    assert new_browser().get("/api/v1/forgotten").status_code == 500


def test_route_knows_who_makes_the_request(browser: TestClient, paco: Account) -> None:
    browser.post("/api/v1/sessions", json=CREDENTIALS)

    response = browser.get("/api/v1/probe")

    assert response.status_code == 200
    assert response.json() == {
        "account_id": paco.id,
        "workshop_id": paco.workshop_id,
        "role": "owner",
    }


def test_temporary_password_only_allows_changing_it(
    browser: TestClient, identity: IdentityTransaction, paco: Account
) -> None:
    """AC-005."""
    with identity() as store:
        store.accounts.update(replace(paco, temporary_password_expires_at=NOW + timedelta(days=7)))
    assert browser.post("/api/v1/sessions", json=CREDENTIALS).json()["must_change_password"]

    blocked = browser.get("/api/v1/probe")
    message = "Antes de seguir, cambia la contraseña temporal."
    error = {"code": "password_change_required", "message": message, "details": {}}
    assert (blocked.status_code, blocked.json()) == (403, {"error": error})
    assert browser.get("/api/v1/sessions/current").status_code == 200

    change = {"current_password": PASSWORD, "new_password": NEW_PASSWORD}
    assert browser.put("/api/v1/accounts/me/password", json=change).status_code == 204
    assert browser.get("/api/v1/probe").status_code == 200


@pytest.mark.usefixtures("paco")
@pytest.mark.parametrize(
    ("path", "status"), [("", 200), ("/file", 200), ("/missing", 404), ("/broken", 500)]
)
def test_renewed_cookie_is_sent_with_any_response(
    browser: TestClient, clock: FakeClock, path: str, status: int
) -> None:
    """AC-101. Si se perdiera, el navegador la olvidaria antes que el servidor."""
    browser.post("/api/v1/sessions", json=CREDENTIALS)
    token = browser.cookies["session"]

    clock.advance(days=1)
    first, second = (browser.get(f"/api/v1/probe{path}") for _ in range(2))

    assert (first.status_code, second.status_code) == (status, status)
    assert first.headers["Set-Cookie"].startswith(f"session={token};")
    assert "Max-Age=2592000" in first.headers["Set-Cookie"]
    assert "Set-Cookie" not in second.headers


@pytest.mark.usefixtures("paco")
def test_nothing_is_cached_unless_the_route_says_so(browser: TestClient) -> None:
    without_session = browser.get("/api/v1/probe")
    entering = browser.post("/api/v1/sessions", json=CREDENTIALS)
    file = browser.get("/api/v1/probe/file")

    assert without_session.headers["Cache-Control"] == "no-store"
    assert entering.headers["Cache-Control"] == "no-store"
    assert file.headers["Cache-Control"] == "private, max-age=60"
