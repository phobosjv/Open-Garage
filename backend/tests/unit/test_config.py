"""Configuracion: claves de IA (SEC-R014, SEC-R015) y clave de sesion."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import Settings, get_settings

FAKE_KEY = "clave-inventada-de-prueba"
SESSION_KEY = "clave-de-pruebas-suficientemente-larga-000000"


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Sin .env real ni variables del equipo donde se ejecutan los tests."""
    workdir = tmp_path / "backend"
    workdir.mkdir()
    monkeypatch.chdir(workdir)
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)


def test_api_key_is_never_shown_when_settings_are_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", FAKE_KEY)

    settings = Settings(secret_key=SESSION_KEY)

    assert settings.anthropic_api_key is not None
    assert settings.anthropic_api_key.get_secret_value() == FAKE_KEY
    assert FAKE_KEY not in repr(settings)
    assert FAKE_KEY not in settings.model_dump_json()


def test_blank_api_key_is_treated_as_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")

    assert Settings(secret_key=SESSION_KEY).gemini_api_key is None


def test_having_an_api_key_does_not_enable_ai(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)

    assert Settings(secret_key=SESSION_KEY).llm_enabled is False


def test_env_file_in_project_root_is_read_from_backend_folder(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text(f"SECRET_KEY={SESSION_KEY}\nMAX_UPLOAD_MB=5\n")

    settings = Settings()  # type: ignore[call-arg]

    assert settings.max_upload_bytes == 5 * 1024 * 1024


def test_short_secret_key_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(secret_key="corta")


def test_invalid_secret_key_stops_startup_without_showing_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AC-201."""
    monkeypatch.setenv("SECRET_KEY", "clave-corta-secreta")
    get_settings.cache_clear()

    with pytest.raises(SystemExit) as stopped:
        get_settings()

    assert "SECRET_KEY" in str(stopped.value)
    assert "clave-corta-secreta" not in str(stopped.value)


def test_secret_key_is_never_shown_when_settings_are_printed() -> None:
    assert SESSION_KEY not in repr(Settings(secret_key=SESSION_KEY))


@pytest.mark.parametrize("megabytes", [0, 1_025])
def test_impossible_upload_limit_stops_startup(megabytes: int) -> None:
    """Mejor al arrancar que en la primera subida (DOC-R009)."""
    with pytest.raises(ValidationError):
        Settings(secret_key=SESSION_KEY, max_upload_mb=megabytes)


@pytest.mark.parametrize("hour", [-1, 24])
def test_impossible_backup_hour_stops_startup(hour: int) -> None:
    with pytest.raises(ValidationError):
        Settings(secret_key=SESSION_KEY, backup_hour=hour)


def test_server_zone_is_utc_unless_told(monkeypatch: pytest.MonkeyPatch) -> None:
    assert Settings(secret_key=SESSION_KEY).zone.key == "UTC"
    monkeypatch.setenv("TZ", "Europe/Madrid")
    assert Settings(secret_key=SESSION_KEY).zone.key == "Europe/Madrid"


@pytest.mark.parametrize("zone", ["Europa/Madrid", "../etc/passwd"])
def test_unknown_zone_stops_startup_saying_which(
    monkeypatch: pytest.MonkeyPatch, zone: str
) -> None:
    monkeypatch.setenv("SECRET_KEY", SESSION_KEY)
    monkeypatch.setenv("TZ", zone)
    get_settings.cache_clear()

    with pytest.raises(SystemExit) as stopped:
        get_settings()

    assert "TZ" in str(stopped.value)
    assert "Europe/Madrid" in str(stopped.value)
