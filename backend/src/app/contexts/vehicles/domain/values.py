"""Comprobaciones comunes a modelos y coches. Un error nunca repite lo escrito (DATA-R002)."""

from __future__ import annotations

import re
import unicodedata

from app.shared.errors import ValidationError

FIRST_YEAR = 1950


def invalid(message: str, *fields: str) -> ValidationError:
    return ValidationError(message, {"fields": list(fields)})


def comparable(text: str) -> str:
    """Dos textos con el mismo resultado cuentan como el mismo (VEH-R006).

    El `+` se conserva porque distingue modelos: el 206+ no es el 206.
    """
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9+]", "", plain.lower())


def valid_text(text: str, field: str, label: str, max_length: int) -> str:
    cleaned = " ".join(text.split())
    if not 1 <= len(cleaned) <= max_length:
        raise invalid(f"{label} debe tener entre 1 y {max_length} caracteres", field)
    return cleaned


def valid_name(text: str, field: str, label: str, max_length: int) -> str:
    """Un texto que se compara: solo con signos, todos serian el mismo."""
    cleaned = " ".join(text.split())
    if len(cleaned) > max_length or not comparable(cleaned).strip("+"):
        raise invalid(
            f"{label} debe tener entre 1 y {max_length} caracteres, con alguna letra o número",
            field,
        )
    return cleaned


def ensure_between(value: int | None, field: str, label: str, lowest: int, highest: int) -> None:
    """Sin valor no hay nada que comprobar."""
    if value is not None and not lowest <= value <= highest:
        raise invalid(f"{label} debe estar entre {lowest} y {highest}", field)
