"""Comprobacion de estado completa (FND-R007)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.platform.migrations import migrate


def test_ready_after_first_start_without_ai(settings: Settings) -> None:
    """AC-001 y AC-301."""
    migrate(settings)

    response = TestClient(create_app(settings)).get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": {"database": "ok", "storage": "ok"}}


def test_not_ready_if_migrations_are_pending(settings: Settings) -> None:
    response = TestClient(create_app(settings)).get("/health/ready")

    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "error", "storage": "ok"}


def test_unwritable_storage_is_reported_without_its_path(settings: Settings) -> None:
    """AC-203. Un fichero en lugar de la carpeta falla tambien como administrador."""
    migrate(settings)
    settings.storage_root.write_text("no es una carpeta")

    response = TestClient(create_app(settings)).get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "checks": {"database": "ok", "storage": "error"}}
    assert str(settings.storage_root) not in response.text
