"""Lo que alguien escribe para buscar. Un error nunca repite lo escrito (DATA-R002)."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass

from app.shared.errors import ValidationError
from app.shared.text import plain

MAX_TEXT_LENGTH = 200
MAX_WORDS = 10

_FIELD = "text"
# «par de la culata» busca «par» y «culata». Sin tildes, como todo lo que se compara.
_ARTICLES = frozenset({"el", "la", "las", "lo", "los", "un", "una"})
_LINKS = frozenset({"a", "al", "con", "de", "del", "en", "o", "para", "por", "que", "se", "y"})
_SAY_NOTHING = _ARTICLES | _LINKS


def _invalid(message: str) -> ValidationError:
    return ValidationError(message, {"fields": [_FIELD]})


def _key(text: str) -> str:
    """Solo sus letras y numeros: «CX-5» y «cx5» quedan igual."""
    return "".join(char for char in plain(text) if char.isalnum())


@dataclass(frozen=True)
class SearchWord:
    key: str

    def is_contained_in(self, text: str) -> bool:
        return self.key in _key(text)


def search_words(text: str) -> tuple[SearchWord, ...]:
    """Las palabras que cuentan, sin repetir (SEA-R005)."""
    if len(text) > MAX_TEXT_LENGTH:
        raise _invalid(f"La búsqueda no puede pasar de {MAX_TEXT_LENGTH} caracteres")
    keys = [key for key in map(_key, text.split()) if key]
    if not keys:
        raise _invalid("Escribe alguna letra o número")
    telling = [key for key in keys if key not in _SAY_NOTHING]
    words = tuple(SearchWord(key) for key in dict.fromkeys(telling or keys))
    if len(words) > MAX_WORDS:
        raise _invalid(f"Usa {MAX_WORDS} palabras como mucho")
    return words


def mention_all(texts: Collection[str | None], words: Collection[SearchWord]) -> bool:
    """Cada palabra tiene que estar en alguno de los textos (SEA-R002)."""
    known = [text for text in texts if text]
    return all(any(word.is_contained_in(text) for text in known) for word in words)
