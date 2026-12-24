"""Puerto de OCR (ADR-0005).

Se usa solo desde el worker, y solo con las paginas sin texto aprovechable y las fotos (ING-R002).
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from app.shared.programs import Engine, StopRequested


class OcrPort(Protocol):
    def extract_text(self, image: Path, stop_requested: StopRequested) -> str:
        """Endereza la imagen y descarta lo que lee con poca seguridad. Vacio si no hay nada."""

    @property
    def engine(self) -> Engine:
        """Falla si el programa o alguno de sus idiomas no esta. Se pregunta antes de leer: una
        mala instalacion no debe dar paginas por leidas."""
