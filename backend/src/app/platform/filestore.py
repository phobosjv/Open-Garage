"""Almacen de ficheros en disco (ADR-0003).

DATA-R003: las rutas guardadas son SIEMPRE relativas a storage_root, para que
mover el almacen a un disco externo sea cambiar una variable de entorno.
SEC-R008: toda ruta se resuelve y se valida contra storage_root.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import BinaryIO

from app.shared.errors import ValidationError

_CHUNK_BYTES = 1024 * 1024


class FileStore:
    def __init__(self, storage_root: Path) -> None:
        self._root = storage_root.resolve()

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

    def write(self, relative_path: str, content: BinaryIO) -> None:
        """Al volver, esta en el disco aunque se vaya la luz. Si falla, no deja nada a medias.

        No sustituye a uno que ya exista.
        """
        path = self.resolve(relative_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        content.seek(0)
        target = path.open("xb")
        try:
            with target:
                shutil.copyfileobj(content, target, _CHUNK_BYTES)
                target.flush()
                os.fsync(target.fileno())
            self._save_names(path.parent)
        except Exception:
            path.unlink(missing_ok=True)
            raise

    def replace(self, relative_path: str, content: BinaryIO) -> None:
        """Como `write`, pero sustituye al que hubiera. Nadie llega a ver uno a medias."""
        unfinished = f"{relative_path}.new"
        # El que dejara un corte de luz.
        self.delete(unfinished)
        self.write(unfinished, content)
        path = self.resolve(relative_path)
        self.resolve(unfinished).replace(path)
        self._save_names(path.parent)

    def delete(self, relative_path: str) -> None:
        self.resolve(relative_path).unlink(missing_ok=True)

    def free_bytes(self) -> int:
        """La carpeta se crea aqui y no al arrancar: sin el disco, lo demas sigue funcionando."""
        self._root.mkdir(parents=True, exist_ok=True)
        return shutil.disk_usage(self._root).free

    def _save_names(self, folder: Path) -> None:
        """El nombre de un fichero lo guarda su carpeta, y el de esta, la de encima.

        Windows no lo permite, y alli solo se desarrolla.
        """
        if os.name != "posix":
            return
        for each in (folder, *folder.parents):
            descriptor = os.open(each, os.O_RDONLY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
            if each == self._root:
                return
