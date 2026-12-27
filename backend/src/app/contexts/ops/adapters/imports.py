"""`entrada/`: el fichero importado, mientras llega y hasta que `copias` lo importa.

Llega a un fichero propio, `<uuid>.parcial`, y solo entero pasa a ser el que espera, de una vez.
"""

from __future__ import annotations

import os
from pathlib import Path
from uuid import uuid4

from app.contexts.ops.adapters.backup_folder import save_names, target_errors
from app.contexts.ops.ports.backups import WaitingImport

INBOX_DIR = "entrada"
# Termina en `.bin`: rclone solo abre asi lo que cifro sin cifrar su nombre.
WAITING_NAME = "importacion.tar.bin"
PARTIAL_SUFFIX = ".parcial"


class LocalIncomingFile:
    def __init__(self, root: Path, folder: Path) -> None:
        self._root = root
        self._folder = folder
        self._path = folder / f"{uuid4().hex}{PARTIAL_SUFFIX}"
        with target_errors():
            self._file = self._path.open("xb")

    def write(self, data: bytes) -> None:
        with target_errors():
            self._file.write(data)

    def keep(self) -> None:
        with target_errors():
            self._file.flush()
            os.fsync(self._file.fileno())
            self._file.close()
            self._path.replace(self._folder / WAITING_NAME)
            save_names(self._folder, self._root)

    def discard(self) -> None:
        self._file.close()
        self._path.unlink(missing_ok=True)


class LocalImportInbox:
    def __init__(self, target: Path) -> None:
        self._root = target.resolve()
        self._folder = self._root / INBOX_DIR

    def receive(self) -> LocalIncomingFile:
        with target_errors():
            self._folder.mkdir(parents=True, exist_ok=True)
        return LocalIncomingFile(self._root, self._folder)

    def waiting(self) -> WaitingImport | None:
        path = self._folder / WAITING_NAME
        with target_errors():
            try:
                size = path.stat().st_size
            except FileNotFoundError:
                return None
        return WaitingImport(path, size)

    def remove_waiting(self) -> None:
        with target_errors():
            (self._folder / WAITING_NAME).unlink(missing_ok=True)

    def remove_partial(self) -> None:
        with target_errors():
            if not self._folder.is_dir():
                return
            for each in self._folder.glob(f"*{PARTIAL_SUFFIX}"):
                each.unlink(missing_ok=True)
