"""Puerto de OCR (ADR-0005).

Se invoca SOLO desde el worker y SOLO cuando el PDF carece de capa de texto
aprovechable. Registra motor y version para el lineage (DATA-R004).
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol


class OcrPort(Protocol):
    def extract_text(self, file_path: Path, langs: str) -> str: ...

    @property
    def engine_name(self) -> str: ...

    @property
    def engine_version(self) -> str: ...
