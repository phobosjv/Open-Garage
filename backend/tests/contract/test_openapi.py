"""El esquema OpenAPI es la fuente de verdad de la API (API-R001)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.config import Settings
from app.main import create_app

FROZEN = Path(__file__).with_name("openapi.json")


def test_api_schema_only_changes_on_purpose(settings: Settings) -> None:
    """Para aceptar un cambio: borra openapi.json, ejecuta esta prueba y revisa el diff."""
    schema = create_app(settings).openapi()
    if not FROZEN.exists():
        text = json.dumps(schema, indent=2, ensure_ascii=False) + "\n"
        FROZEN.write_text(text, encoding="utf-8", newline="\n")
        pytest.fail("Se ha creado openapi.json. Revisalo y vuelve a ejecutar la prueba.")

    assert schema == json.loads(FROZEN.read_text(encoding="utf-8"))
