"""Errores de dominio (CODE-R008).

El dominio lanza estos errores. Los adaptadores HTTP los traducen a respuestas
con el formato uniforme de API-R003. El dominio nunca conoce codigos HTTP.
"""

from __future__ import annotations

import math
from datetime import timedelta


class DomainError(Exception):
    """Raiz de todos los errores de negocio."""

    code = "domain_error"

    def __init__(self, message: str, details: dict[str, object] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ValidationError(DomainError):
    """Los datos de entrada no cumplen una regla de negocio."""

    code = "validation_error"


class NotFoundError(DomainError):
    """La entidad solicitada no existe."""

    code = "not_found"


class ConflictError(DomainError):
    """La operacion choca con el estado actual (por ejemplo, un duplicado)."""

    code = "conflict"


class PermissionDeniedError(DomainError):
    """El usuario no tiene permiso para esta operacion."""

    code = "permission_denied"

    def __init__(self, message: str = "No tienes permiso para esta operación") -> None:
        super().__init__(message)


class UnauthenticatedError(DomainError):
    """No hay sesion, ha caducado o se ha cerrado."""

    code = "unauthenticated"

    def __init__(self) -> None:
        super().__init__("Tu sesión ha terminado. Vuelve a entrar.")


class InvalidCredentialsError(DomainError):
    """Acceso fallido. No admite otro mensaje: el motivo no se revela (IDN-R009)."""

    code = "invalid_credentials"

    def __init__(self) -> None:
        super().__init__(
            "Usuario o contraseña incorrectos. Si no la recuerdas, pide que te la restablezcan."
        )


class TooManyAttemptsError(DomainError):
    """Hay que esperar antes de volver a intentarlo (SEC-R004)."""

    code = "too_many_attempts"

    def __init__(self, wait: timedelta) -> None:
        minutes = math.ceil(wait / timedelta(minutes=1))
        super().__init__(
            "Demasiados intentos. Vuelve a probar en "
            f"{minutes} {'minuto' if minutes == 1 else 'minutos'}.",
            {"retry_after_seconds": math.ceil(wait.total_seconds())},
        )


class PasswordChangeRequiredError(DomainError):
    """La contrasena temporal sigue sin cambiarse (IDN-R005)."""

    code = "password_change_required"

    def __init__(self) -> None:
        super().__init__("Antes de seguir, cambia la contraseña temporal.")


class FileTooLargeError(DomainError):
    """Supera el maximo. El de los documentos lo pone el `admin` (DOC-R009)."""

    code = "file_too_large"

    def __init__(self, max_upload_mb: int, what: str = "El documento") -> None:
        super().__init__(
            f"{what} supera el máximo de {max_upload_mb} MB", {"max_upload_mb": max_upload_mb}
        )


class StorageFullError(DomainError):
    """El disco se comparte con otros programas: llenarlo los pararia tambien (ADR-0017)."""

    code = "storage_full"

    def __init__(self, what: str = "el documento") -> None:
        super().__init__(f"No queda espacio para guardar {what}")


class ServiceUnavailableError(DomainError):
    """Un servicio opcional no esta disponible (ARCH-R008).

    Se usa, por ejemplo, cuando el asistente esta desactivado o el modelo local
    no responde. Nunca debe impedir el resto de la aplicacion.
    """

    code = "service_unavailable"
