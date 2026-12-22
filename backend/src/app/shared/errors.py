"""Errores de dominio (CODE-R008).

El dominio lanza estos errores. Los adaptadores HTTP los traducen a respuestas
con el formato uniforme de API-R003. El dominio nunca conoce codigos HTTP.
"""

from __future__ import annotations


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


class ServiceUnavailableError(DomainError):
    """Un servicio opcional no esta disponible (ARCH-R008).

    Se usa, por ejemplo, cuando el asistente esta desactivado o el modelo local
    no responde. Nunca debe impedir el resto de la aplicacion.
    """

    code = "service_unavailable"
