"""Contrasenas: que se exige y como se genera una temporal (IDN-R005, IDN-R015).

Los mensajes nunca repiten lo escrito (SEC-R001).
"""

from __future__ import annotations

import secrets
import unicodedata

from app.contexts.identity.domain.account import normalize_username
from app.shared.errors import ValidationError

MIN_LENGTH = 12
MAX_LENGTH = 128

# Sin los que se confunden al dictarla o copiarla: 0 y o; 1, i y l.
_READABLE_CHARACTERS = "abcdefghjkmnpqrstuvwxyz23456789"
_GROUPS = 4
_GROUP_LENGTH = 4


def normalize_password(text: str) -> str:
    """Una «ñ» puede llegar codificada de dos formas, segun el teclado."""
    return unicodedata.normalize("NFC", text)


def valid_new_password(text: str, username: str, current: str | None = None) -> str:
    """Devuelve la contrasena lista para calcular su hash, o explica por que no vale.

    `current` es la que su titular acaba de escribir como actual.
    """
    password = normalize_password(text)
    if len(password) < MIN_LENGTH:
        raise _rejection(f"La contraseña debe tener al menos {MIN_LENGTH} caracteres")
    if len(password) > MAX_LENGTH:
        raise _rejection(f"La contraseña no puede pasar de {MAX_LENGTH} caracteres")
    if normalize_username(password) == normalize_username(username):
        raise _rejection("La contraseña no puede ser el nombre de usuario")
    if current is not None and password == normalize_password(current):
        raise _rejection("La contraseña nueva debe ser distinta de la actual")
    return password


def _rejection(message: str) -> ValidationError:
    return ValidationError(message, {"fields": ["password"]})


def generate_temporary_password() -> str:
    """Dieciseis caracteres en grupos de cuatro, como `k7mf-q2xr-9hdt-w4pb`."""
    return "-".join(
        "".join(secrets.choice(_READABLE_CHARACTERS) for _ in range(_GROUP_LENGTH))
        for _ in range(_GROUPS)
    )
