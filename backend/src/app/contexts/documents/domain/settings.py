"""Lo que el `admin` ajusta para todos los talleres (DOC-R009)."""

from __future__ import annotations

from dataclasses import dataclass

from app.shared.errors import ValidationError

# nginx no puede leer el ajuste: deja pasar hasta un poco mas que esto.
HIGHEST_UPLOAD_MB = 1_024


@dataclass(frozen=True)
class DocumentSettings:
    max_upload_mb: int

    def __post_init__(self) -> None:
        if not 1 <= self.max_upload_mb <= HIGHEST_UPLOAD_MB:
            raise ValidationError(
                f"El tamaño máximo debe estar entre 1 y {HIGHEST_UPLOAD_MB} MB",
                {"fields": ["max_upload_mb"]},
            )
