"""Textos escritos por personas. Un error nunca repite lo escrito (DATA-R002)."""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

from app.shared.errors import ValidationError

_NOT_ASCII = re.compile(r"[^\x00-\x7f]")
_NOT_COMPARED = re.compile(r"[^a-z0-9+]")


def plain(text: str) -> str:
    """En minusculas y sin tildes, para comparar u ordenar. La «ñ» queda como «n»."""
    if text.isascii():  # casi siempre, y asi no se mira letra a letra
        return text.lower()
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).lower()


def comparable(text: str) -> str:
    """Dos textos con el mismo resultado cuentan como el mismo (VEH-R006, OBD-R002).

    El `+` se conserva porque distingue modelos: el 206+ no es el 206.
    """
    return _NOT_COMPARED.sub("", plain(text))


@lru_cache(maxsize=1024)
def _plain_letter(letter: str) -> str:
    changed = plain(letter)
    return changed if len(changed) == 1 else letter


def plain_in_place(text: str) -> str:
    """Lo mismo, letra a letra: lo que este en un sitio, en `text` esta en el mismo."""
    return _NOT_ASCII.sub(lambda letter: _plain_letter(letter[0]), text).lower()


def one_line(text: str, field: str, label: str, max_length: int) -> str:
    """Sin espacios de sobra. Solo con signos no serviria para reconocer nada."""
    cleaned = " ".join(text.split())
    if len(cleaned) > max_length or not any(char.isalnum() for char in cleaned):
        raise ValidationError(
            f"{label} debe tener entre 1 y {max_length} caracteres, con alguna letra o número",
            {"fields": [field]},
        )
    return cleaned


def several_lines(text: str, field: str, label: str, max_length: int) -> str | None:
    """Conserva los saltos de linea. En blanco es lo mismo que no escribir nada.

    `label` llega hasta el verbo, que depende de el: «Las notas no pueden».
    """
    cleaned = text.strip()
    if len(cleaned) > max_length:
        raise ValidationError(f"{label} pasar de {max_length} caracteres", {"fields": [field]})
    return cleaned or None
