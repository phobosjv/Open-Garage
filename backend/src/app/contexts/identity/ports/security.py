"""Contrasenas y huellas: lo que `identity` necesita para no guardar secretos."""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol


class PasswordHasher(Protocol):
    """Tarda decimas de segundo: nunca dentro de una transaccion (PERS-R002)."""

    def hash(self, password: str) -> str: ...
    def verify(self, password_hash: str, password: str) -> bool: ...

    def needs_rehash(self, password_hash: str) -> bool:
        """Si se calculo con un coste distinto del actual."""


# Con el mismo texto da siempre la misma huella, y de ella no se vuelve al texto (IDN-R011).
Fingerprint = Callable[[str], str]
