"""El logo de la aplicacion en el disco (ARCH-R003).

Va fuera de la transaccion, como la foto de portada de los coches: al ponerlo, primero se guarda y
despues se anota. Al quitarlo, al reves. Asi puede sobrar un fichero, pero nunca faltar.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class SavedLogo:
    """Rutas relativas a `STORAGE_ROOT` (DATA-R003)."""

    logo_path: str
    icon_path: str


class LogoFiles(Protocol):
    def save(self, content: bytes) -> SavedLogo:
        """Lo vuelve a guardar sin nada mas que la imagen, y saca su icono (IDN-R019).

        Lee el tamano antes de abrirlo. Los nombres de los ficheros son nuevos cada vez y no dicen
        nada. Lanza InvalidLogoError si no vale, sin dejar nada en el disco.
        """

    def locate(self, relative_path: str) -> Path: ...

    def delete(self, relative_path: str) -> None:
        """No falla si ya no estaba."""

    def free_bytes(self) -> int: ...
