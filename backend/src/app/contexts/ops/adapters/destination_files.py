"""secretos/: los datos de acceso del destino (OPS-R007, ADR-0025, ops_contracts.md).

Fuera de la base de datos y de las copias, y solo los lee su dueno (0600). Se escriben al lado y se
ponen en su sitio de una vez: nadie lee unos a medias.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict
from pathlib import Path
from uuid import uuid4

from app.contexts.ops.domain.destination import RemoteSettings, remote_settings

CURRENT_NAME = "destino.json"
NEW_NAME = "destino-nuevo.json"
_FORMAT = 1
_HEADER = ("format", "kind")
_PRIVATE_FILE = 0o600
_PRIVATE_FOLDER = 0o700


class LocalDestinationSettings:
    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def save_new(self, settings: RemoteSettings) -> None:
        self._folder.mkdir(mode=_PRIVATE_FOLDER, parents=True, exist_ok=True)
        document = {"format": _FORMAT, "kind": settings.place.kind.value, **asdict(settings)}
        _write_private(self._folder / NEW_NAME, json.dumps(document))

    def new(self) -> RemoteSettings | None:
        return self._read(NEW_NAME)

    def current(self) -> RemoteSettings | None:
        return self._read(CURRENT_NAME)

    def promote_new(self) -> bool:
        try:
            (self._folder / NEW_NAME).replace(self._folder / CURRENT_NAME)
        except FileNotFoundError:
            return False
        return True

    def discard_new(self) -> None:
        (self._folder / NEW_NAME).unlink(missing_ok=True)

    def remove(self) -> None:
        for name in (CURRENT_NAME, NEW_NAME):
            (self._folder / name).unlink(missing_ok=True)

    def _read(self, name: str) -> RemoteSettings | None:
        """Se comprueban otra vez: un fichero que no es de esta version no se usa a ciegas."""
        try:
            text = (self._folder / name).read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        document = json.loads(text)
        if document.get("format") != _FORMAT:
            raise ValueError("Los datos del destino tienen un formato que no se conoce")
        values = {key: value for key, value in document.items() if key not in _HEADER}
        return remote_settings(str(document.get("kind")), values)


def _write_private(path: Path, text: str) -> None:
    """Nace con 0600: no hay un momento en que otro pueda leerlo."""
    partial = path.with_name(f"{path.name}.{uuid4().hex}.parcial")
    descriptor = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL, _PRIVATE_FILE)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        partial.replace(path)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
