"""Lo que se escribe para buscar un codigo, ya partido (obd_spec.md, «Buscar»).

Un error nunca repite lo escrito (SEA-R006).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.contexts.obd.domain.values import invalid
from app.shared.text import plain

MAX_TEXT_LENGTH = 200
MAX_WORDS = 10

# Lo que puede ser el principio de un codigo valido: «P9999» no lo es, y se busca como palabras.
_CODE_BEGINNING = re.compile(r"[PCBU](?:[0-3][0-9A-F]{0,3})?")
# Una letra o un numero. `\w` tambien cuenta el guion bajo.
_WORD = re.compile(r"[^\W_]+")


def words_of(text: str) -> tuple[str, ...]:
    """Sin mayusculas, tildes ni signos: «A/C» son «a» y «c»."""
    return tuple(_WORD.findall(plain(text)))


def search_key(title: str, title_en: str | None) -> str:
    """Las palabras de los dos titulos, separadas por un espacio, para buscar por su principio."""
    return " ".join(words_of(f"{title} {title_en or ''}"))


@dataclass(frozen=True)
class CodeQuery:
    """Sin principio de codigo ni palabras, salen todos."""

    code_beginning: str | None = None
    words: tuple[str, ...] = ()

    @classmethod
    def parse(cls, text: str | None) -> CodeQuery:
        if text is not None and len(text) > MAX_TEXT_LENGTH:
            raise invalid(f"La búsqueda no puede pasar de {MAX_TEXT_LENGTH} caracteres", "text")
        together = "".join((text or "").split()).upper()
        if _CODE_BEGINNING.fullmatch(together):
            return cls(code_beginning=together)
        words = tuple(dict.fromkeys(words_of(text or "")))
        if len(words) > MAX_WORDS:
            raise invalid(f"Usa {MAX_WORDS} palabras como mucho", "text")
        return cls(words=words)
