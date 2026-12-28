"""Configuracion por entorno (Twelve-Factor).

Fuente unica de los parametros de ejecucion. Nada de leer os.environ disperso
por el codigo: todo pasa por aqui y se inyecta desde container.py (ARCH-R005).
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, ValidationError, field_validator
from pydantic_core import ErrorDetails
from pydantic_settings import BaseSettings, SettingsConfigDict

# Lo que da `openssl rand -base64 33` son 44 (ops_contracts.md).
MIN_BACKUP_KEY_LENGTH = 32
# Existe mientras se restaura una copia (OPS-R009). Lo miran la API, el worker, `copias` y
# `migrate`.
MAINTENANCE_FLAG_NAME = "mantenimiento"
# Junto a la base de datos: los datos de acceso del destino de las copias (OPS-R007). No entra en
# las copias, que llevan la base y los documentos, nada mas.
SECRETS_DIR_NAME = "secretos"


class Settings(BaseSettings):
    # El .env vive en la raiz del proyecto y el backend se ejecuta desde backend/.
    # env_ignore_empty: una clave en blanco equivale a no tener clave.
    # hide_input_in_errors: un valor incorrecto puede ser un secreto (FND-R001).
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        extra="ignore",
        env_ignore_empty=True,
        hide_input_in_errors=True,
    )

    app_env: str = "development"
    secret_key: SecretStr = Field(min_length=32)

    database_path: Path = Path("./data/taller.db")
    storage_root: Path = Path("./data/storage")
    backup_target_path: Path = Path("./data/backups")
    # La hora de la copia diaria, en la del servidor (OPS-R001).
    backup_hour: int = Field(default=3, ge=0, le=23)
    # La zona horaria del servidor. Es la misma variable que leen el sistema y los programas.
    tz: str = "UTC"
    # Cifra lo que sale del servidor: lo exportado y el destino (OPS-R005). El panel dice si la hay,
    # nunca cual (SEC-R015). Sin ella, la copia del servidor se hace igual.
    backup_encryption_key: SecretStr | None = None

    ocr_enabled: bool = True
    ocr_langs: str = "spa+eng"
    # Hasta que el admin lo cambie desde la web (DOC-R009). El tope es el de nginx.
    max_upload_mb: int = Field(default=200, ge=1, le=1024)

    # ADR-0006: con llm_enabled=False la aplicacion funciona igual, sin asistente.
    llm_enabled: bool = False
    llm_base_url: str = "http://ollama:11434"
    llm_model: str = "qwen2.5:3b-instruct"

    # ADR-0011: claves de proveedores externos. SecretStr evita que aparezcan en
    # logs o trazas (SEC-R015). Tener clave no activa el proveedor (SEC-R014).
    openai_api_key: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    nvidia_api_key: SecretStr | None = None

    log_level: str = "INFO"
    session_cookie_secure: bool = True

    @field_validator("tz")
    @classmethod
    def _known_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as error:
            raise ValueError("zona horaria desconocida, por ejemplo Europe/Madrid") from error
        return value

    @property
    def zone(self) -> ZoneInfo:
        return ZoneInfo(self.tz)

    @property
    def has_backup_key(self) -> bool:
        key = self.backup_encryption_key
        return key is not None and len(key.get_secret_value()) >= MIN_BACKUP_KEY_LENGTH

    @property
    def maintenance_flag(self) -> Path:
        return self.backup_target_path / MAINTENANCE_FLAG_NAME

    @property
    def secrets_path(self) -> Path:
        return self.database_path.parent / SECRETS_DIR_NAME

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.database_path}"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def is_development(self) -> bool:
        return self.app_env == "development"


def _explain(item: ErrorDetails) -> str:
    """Nombra la variable y el problema, nunca el valor recibido (FND-R001)."""
    name = str(item["loc"][0]).upper()
    if item["type"] == "missing":
        return f"{name}: falta"
    if item["type"] == "too_short":
        return f"{name}: demasiado corta, minimo {item['ctx']['min_length']} caracteres"
    return f"{name}: {item['msg']}"


@lru_cache
def get_settings() -> Settings:
    """Lee la configuracion o detiene el arranque con un mensaje claro (FND-R001)."""
    try:
        return Settings()  # type: ignore[call-arg]
    except ValidationError as error:
        problems = "\n".join(f"  - {_explain(item)}" for item in error.errors())
        raise SystemExit(f"Configuracion no valida. Revisa el fichero .env:\n{problems}") from None
