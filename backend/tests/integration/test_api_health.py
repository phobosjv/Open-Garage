"""La API arranca con la configuracion minima y sin IA (ARCH-R008)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("SECRET_KEY", "clave-de-pruebas-suficientemente-larga-000000")
    monkeypatch.setenv("LLM_ENABLED", "false")
    get_settings.cache_clear()
    from app.main import create_app

    yield TestClient(create_app())
    get_settings.cache_clear()


def test_health_responds_without_ai(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
