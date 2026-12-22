"""Almacen de ficheros en disco (ADR-0003).

DATA-R003: las rutas guardadas son SIEMPRE relativas a storage_root, para que
mover el almacen a un disco externo sea cambiar una variable de entorno.
SEC-R008: toda ruta se resuelve y se valida contra storage_root.
"""

from __future__ import annotations

from pathlib import Path

from app.shared.errors import ValidationError


class FileStore:
    def __init__(self, storage_root: Path) -> None:
        self._root = storage_root.resolve()
        self._root.mkdir(parents=True, exist_ok=True)

    def resolve(self, relative_path: str) -> Path:
        """Devuelve la ruta absoluta, rechazando cualquier salida del almacen."""
        candidate = (self._root / relative_path).resolve()
        if not candidate.is_relative_to(self._root):
            raise ValidationError("Ruta de fichero no permitida")
        return candidate

    def relative_path_for(self, content_hash: str, extension: str) -> str:
        """Reparte por prefijo de hash para no acumular miles de entradas."""
        safe_ext = extension.lower().lstrip(".")
        return f"{content_hash[:2]}/{content_hash[2:4]}/{content_hash}.{safe_ext}"
