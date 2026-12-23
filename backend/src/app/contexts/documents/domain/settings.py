"""Lo que el `admin` ajusta para todos los talleres (DOC-R009)."""

from __future__ import annotations

from dataclasses import dataclass

from app.shared.errors import ValidationError

# nginx no puede leer el ajuste: deja pasar hasta un poco mas que esto.
HIGHEST_UPLOAD_MB = 1_024
# El disco se comparte con otros programas del servidor (ADR-0017).
MIN_FREE_BYTES = 2 * 1024**3


@dataclass(frozen=True)
class DocumentSettings:
    max_upload_mb: int

    def __post_init__(self) -> None:
        if not 1 <= self.max_upload_mb <= HIGHEST_UPLOAD_MB:
            raise ValidationError(
                f"El tamaño máximo debe estar entre 1 y {HIGHEST_UPLOAD_MB} MB",
                {"fields": ["max_upload_mb"]},
            )

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024**2
