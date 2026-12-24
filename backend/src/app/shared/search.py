"""Lo que alguien escribe para buscar. Un error nunca repite lo escrito (DATA-R002)."""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from functools import cached_property
from itertools import chain, product, zip_longest

from app.shared.errors import ValidationError
from app.shared.text import plain

MAX_TEXT_LENGTH = 200
MAX_WORDS = 10

_FIELD = "text"
# «par de la culata» busca «par» y «culata». Sin tildes, como todo lo que se compara.
_ARTICLES = frozenset({"el", "la", "las", "lo", "los", "un", "una"})
_LINKS = frozenset({"a", "al", "con", "de", "del", "en", "o", "para", "por", "que", "se", "y"})
_SAY_NOTHING = _ARTICLES | _LINKS

# Una letra o un numero. `\w` tambien cuenta el guion bajo, que en un fichero separa.
_CHARACTER = r"[^\W_]"
_CHUNK = re.compile(f"{_CHARACTER}+")
_LETTERS_OR_DIGITS = re.compile(r"[^\W\d_]+|\d+")
# Lo que puede haber en medio de «5W-30». Con un tope: si no, el trozo que se ensena no lo tendria.
_SIGNS = r"[\W_]{1,20}"

# Con menos, «par» encontraria «para».
_MIN_BEGINNING = 4
# Con mas partes, las formas de juntarlas serian demasiadas.
_MAX_PARTS = 4
# «cv» y «kg» no tienen plural.
_MIN_NOUN = 3


def _invalid(message: str) -> ValidationError:
    return ValidationError(message, {"fields": [_FIELD]})


def _chunks(text: str) -> tuple[str, ...]:
    """Lo que queda entre los signos: «CX-5» son «cx» y «5»."""
    return tuple(_CHUNK.findall(plain(text)))


@dataclass(frozen=True)
class WordForm:
    """Una de las maneras en que puede estar escrita: «5w30», «5w 30»..."""

    text: str
    is_beginning: bool = False  # vale tambien lo que empieza asi

    def covers(self, other: WordForm) -> bool:
        """«motor», como principio, ya encuentra «motores»: contarla otra vez pesaria doble."""
        return self.is_beginning and other.text.startswith(self.text)

    @property
    def pattern(self) -> str:
        ending = f"{_CHARACTER}*" if self.is_beginning else ""
        return _SIGNS.join(self.text.split()) + ending


@dataclass(frozen=True)
class SearchWord:
    """`chunks` es lo escrito, sin sus signos. Un texto la lleva si lleva alguna de sus formas."""

    chunks: tuple[str, ...]

    @property
    def key(self) -> str:
        """«CX-5» y «cx5» quedan igual."""
        return "".join(self.chunks)

    @cached_property
    def forms(self) -> Sequence[WordForm]:
        if len(self.chunks) == 1 and self.key.isalpha():
            written = _as_written(self.key)
            others = map(WordForm, sorted(_singular_and_plural(self.key)))
            return [written, *(form for form in others if not written.covers(form))]
        return [_as_written(text) for text in sorted(_together_and_apart(self.chunks))]

    @property
    def pattern(self) -> str:
        return "|".join(form.pattern for form in self.forms)

    @cached_property
    def _expression(self) -> re.Pattern[str]:
        return pattern_of([self])

    def is_in(self, text: str) -> bool:
        """Como palabra (SEA-R005). El indice de los documentos aplica las mismas reglas."""
        return self._expression.search(plain(text)) is not None

    def is_contained_in(self, text: str) -> bool:
        """En cualquier parte: cuatro cifras encuentran una matricula."""
        return self.key in "".join(_chunks(text))


def _as_written(text: str) -> WordForm:
    return WordForm(text, is_beginning=len(text.split()[-1]) >= _MIN_BEGINNING)


def _singular_and_plural(word: str) -> set[str]:
    """Sin diccionario: alguna de las formas puede no existir, y no molesta."""
    if len(word) < _MIN_NOUN:
        return set()
    forms = {f"{word}es"}
    if not word.endswith("s"):
        forms.add(f"{word}s")
    if word.endswith("z"):
        forms.add(f"{word[:-1]}ces")
    for ending, singular in (("s", ""), ("es", ""), ("ces", "z")):
        stem = word.removesuffix(ending)
        if stem != word and len(stem + singular) >= _MIN_NOUN:
            forms.add(stem + singular)
    return forms


def _together_and_apart(chunks: Collection[str]) -> set[str]:
    """«5w30» tambien es «5w 30», y «cx 5», «cx5»."""
    parts = [part for chunk in chunks for part in _LETTERS_OR_DIGITS.findall(chunk)]
    if len(parts) > _MAX_PARTS:
        return {" ".join(chunks), "".join(chunks)}
    gaps = product(("", " "), repeat=len(parts) - 1)
    return {"".join(chain(*zip_longest(parts, gap, fillvalue=""))) for gap in gaps}


def pattern_of(words: Collection[SearchWord]) -> re.Pattern[str]:
    """Para un texto sin mayusculas ni tildes. `lastindex` dice cual de las palabras es."""
    options = "|".join(f"({word.pattern})" for word in words)
    return re.compile(f"(?<!{_CHARACTER})(?:{options})(?!{_CHARACTER})")


def search_words(text: str) -> tuple[SearchWord, ...]:
    """Las palabras que cuentan, sin repetir (SEA-R005)."""
    if len(text) > MAX_TEXT_LENGTH:
        raise _invalid(f"La búsqueda no puede pasar de {MAX_TEXT_LENGTH} caracteres")
    written = [SearchWord(chunks) for chunks in map(_chunks, text.split()) if chunks]
    if not written:
        raise _invalid("Escribe alguna letra o número")
    telling = [word for word in written if word.key not in _SAY_NOTHING]
    words: dict[str, SearchWord] = {}
    for word in telling or written:
        words.setdefault(word.key, word)
    if len(words) > MAX_WORDS:
        raise _invalid(f"Usa {MAX_WORDS} palabras como mucho")
    return tuple(words.values())


def mention_all(texts: Collection[str | None], words: Collection[SearchWord]) -> bool:
    """Cada palabra tiene que estar en alguno de los textos (SEA-R002)."""
    known = [text for text in texts if text]
    return all(any(word.is_contained_in(text) for text in known) for word in words)
