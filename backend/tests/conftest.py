"""Fixtures compartidas.

TEST-R006: sin datos reales. Todos los vehiculos, VINs y documentos de prueba
son inventados.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.platform.db import create_db_engine, create_session_factory


@pytest.fixture
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    """Sin el .env ni las variables del equipo.

    Cambiarian el resultado, y entre ellas puede haber claves reales.
    """
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    return Settings(
        _env_file=None,
        secret_key="clave-de-pruebas-suficientemente-larga-000000",
        database_path=tmp_path / "test.db",
        storage_root=tmp_path / "storage",
        backup_target_path=tmp_path / "backups",
        llm_enabled=False,
        ocr_enabled=False,
    )


@pytest.fixture
def session_factory(settings: Settings) -> sessionmaker[Session]:
    """SQLite real y temporal (TEST-R004). Nada de mocks del repositorio."""
    engine = create_db_engine(settings.database_url, settings.database_path.parent)
    return create_session_factory(engine)


@pytest.fixture
def db_session(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    session = session_factory()
    yield session
    session.close()
