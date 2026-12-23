"""Las fotos de portada en el disco (ARCH-R003).

Van fuera de la transaccion: el disco no se puede deshacer. Al poner una, primero se guarda la foto
y despues se anota en el coche. Al quitarla, al reves. Asi puede sobrar un fichero, pero nunca
faltar.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol


class VehiclePhotos(Protocol):
    def save(self, content: bytes) -> str:
        """Guarda una nueva, reducida y sin sus datos, y devuelve su ruta relativa (VEH-R010).

        Lanza InvalidPhotoError si no se admite, sin dejar nada en el disco.
        """

    def locate(self, relative_path: str) -> Path: ...

    def delete(self, relative_path: str) -> None:
        """No falla si ya no estaba."""

    def free_bytes(self) -> int: ...
