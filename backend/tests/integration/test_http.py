"""Formato de error y registro de peticiones (FND-R004, FND-R005)."""

from __future__ import annotations

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import Settings
from app.main import create_app
from app.platform.db import create_db_engine
from app.shared.errors import (
    ConflictError,
    DomainError,
    NotFoundError,
    PermissionDeniedError,
    ServiceUnavailableError,
    ValidationError,
)

PLATE = "1234ABC"
SESSION = "sesion-inventada"

DOMAIN_ERRORS: dict[str, tuple[DomainError, int]] = {
    "validation_error": (ValidationError("m"), 422),
    "permission_denied": (PermissionDeniedError("m"), 403),
    "not_found": (NotFoundError("m"), 404),
    "conflict": (ConflictError("m", {"id": "1"}), 409),
    "service_unavailable": (ServiceUnavailableError("m"), 503),
    "domain_error": (DomainError("m"), 400),
}


def _add_probe_routes(app: FastAPI) -> None:
    @app.get("/probe/items/{item_id}")
    def item(item_id: int) -> dict[str, int]:
        return {"id": item_id}

    @app.get("/probe/domain/{code}")
    def domain(code: str) -> None:
        raise DOMAIN_ERRORS[code][0]

    @app.get("/probe/unexpected")
    def unexpected() -> None:
        raise RuntimeError("detalle interno")


@pytest.fixture
def client(settings: Settings) -> TestClient:
    app = create_app(settings)
    _add_probe_routes(app)
    return TestClient(app)


@pytest.mark.parametrize("code", DOMAIN_ERRORS)
def test_domain_error_has_uniform_format(client: TestClient, code: str) -> None:
    error, status = DOMAIN_ERRORS[code]

    response = client.get(f"/probe/domain/{code}")

    assert response.status_code == status
    assert response.json() == {"error": {"code": code, "message": "m", "details": error.details}}


def test_unexpected_error_hides_details_and_logs_them(
    client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-204."""
    response = client.get("/probe/unexpected")

    request_id = response.headers["X-Request-ID"]
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert response.json()["error"]["details"] == {"request_id": request_id}
    assert "detalle interno" not in response.text
    log = capsys.readouterr().out
    assert "detalle interno" in log
    assert request_id in log


def test_sensitive_values_never_reach_the_log(
    client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-205."""
    client.get(f"/probe/items/7?q={PLATE}", headers={"Cookie": f"session={SESSION}"})
    client.get(f"/no-existe/{PLATE}?q={PLATE}")

    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    requests = [line for line in lines if line["event"] == "http_request"]
    assert [line["route"] for line in requests] == ["/probe/items/{item_id}", "sin_ruta"]
    assert PLATE not in str(lines)
    assert SESSION not in str(lines)


def test_sql_error_does_not_log_the_data(
    settings: Settings, client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    """DATA-R002: SQLAlchemy anade los valores al mensaje de error si no se le impide."""
    engine = create_db_engine(settings.database_url, settings.database_path.parent)

    @client.app.get("/probe/sql")  # type: ignore[attr-defined]
    def sql() -> None:
        with engine.connect() as connection:
            connection.execute(text("INSERT INTO no_existe VALUES (:plate)"), {"plate": PLATE})

    assert client.get("/probe/sql").status_code == 500
    log = capsys.readouterr().out
    assert "no_existe" in log
    assert PLATE not in log


def test_invalid_field_is_named_without_its_value(client: TestClient) -> None:
    """AC-206."""
    response = client.get(f"/probe/items/{PLATE}")

    assert response.status_code == 422
    assert response.json()["error"]["details"] == {"fields": ["path.item_id"]}
    assert PLATE not in response.text


def test_framework_errors_use_the_same_format(client: TestClient) -> None:
    missing = client.get("/no-existe")
    wrong_method = client.post("/probe/items/7")

    assert (missing.status_code, missing.json()["error"]["code"]) == (404, "not_found")
    assert wrong_method.status_code == 405
    assert wrong_method.json()["error"]["code"] == "method_not_allowed"


def test_request_id_sent_by_client_is_ignored(client: TestClient) -> None:
    response = client.get("/health", headers={"X-Request-ID": "falso"})

    assert response.headers["X-Request-ID"] != "falso"


def test_api_docs_exist_only_in_development(settings: Settings) -> None:
    """SEC-R005."""
    production = settings.model_copy(update={"app_env": "production"})

    assert TestClient(create_app(settings)).get("/api/docs").status_code == 200
    assert TestClient(create_app(production)).get("/api/docs").status_code == 404
    assert TestClient(create_app(production)).get("/api/openapi.json").status_code == 404
