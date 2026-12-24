"""Lo que se encuentra al buscar documentos (SEA-R003 y SEA-R008).

El texto de un documento es tan privado como el: no sale al mostrar un objeto en un registro
(DATA-R002).
"""

from __future__ import annotations

import unicodedata
from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from itertools import takewhile
from typing import NamedTuple

from app.contexts.documents.domain.document import Document
from app.shared.errors import ValidationError
from app.shared.search import SearchWord, pattern_of
from app.shared.text import plain_in_place

FIRST_YEAR = 1950
MAX_MATCHES = 3

_EXCERPT_LENGTH = 200
# Lo que se lee antes de la primera palabra encontrada.
_LEAD_IN = 60
# Con lo anterior, siempre cabe en el trozo. Un PDF mal leido puede traer miles de letras juntas.
_LONGEST_MARK = 100
_CUT = "…"


class Fit(StrEnum):
    """Por que sirve para el coche elegido. De lo mas suyo a lo mas general."""

    VEHICLE = "vehicle"
    MODEL = "model"
    OTHER_ENGINE = "other_engine"
    GENERAL = "general"


class MatchSource(StrEnum):
    PAGE = "page"
    ANNOTATION = "annotation"


@dataclass(frozen=True)
class Fragment:
    text: str = field(repr=False)
    is_match: bool


@dataclass(frozen=True, kw_only=True)
class Match:
    source: MatchSource
    # None en lo que no tiene paginas, y en una anotacion que no la indica.
    page: int | None
    fragments: Sequence[Fragment]


@dataclass(frozen=True, kw_only=True)
class FoundDocument:
    document: Document
    fit: Fit | None = None
    match_count: int = 0
    matches: Sequence[Match] = ()


def ensure_possible_year(year: int, now: datetime) -> None:
    last = now.year + 1
    if not FIRST_YEAR <= year <= last:
        raise ValidationError(
            f"El año debe estar entre {FIRST_YEAR} y {last}", {"fields": ["year"]}
        )


def excerpt(text: str, words: Collection[SearchWord]) -> Sequence[Fragment]:
    """El trozo con mas palabras distintas, partido para poder resaltarlas."""
    # Una tilde suelta seria un signo, y partiria la palabra.
    text = unicodedata.normalize("NFC", text)
    found = [
        _Mention(each.start(), min(each.end(), each.start() + _LONGEST_MARK), each.lastindex)
        for each in pattern_of(words).finditer(plain_in_place(text))
    ]
    first = _start_of_the_best(found, len(words)) if found else _NOTHING
    start = _cut_before(text, first.start)
    end = _cut_after(text, first.end, start + _EXCERPT_LENGTH)
    shown = [each for each in found if start <= each.start and each.end <= end]
    return list(_split(text, start, end, shown))


class _Mention(NamedTuple):
    start: int
    end: int
    word: int | None


_NOTHING = _Mention(0, 0, None)


def _start_of_the_best(found: Sequence[_Mention], wanted: int) -> _Mention:
    best, most = found[0], 0
    for number, first in enumerate(found):
        words = len({each.word for each in _close_to(first, found[number:])})
        if words > most:
            best, most = first, words
        if most == wanted:
            break
    return best


def _close_to(first: _Mention, following: Sequence[_Mention]) -> Iterator[_Mention]:
    """Las que caben en el mismo trozo."""
    return takewhile(lambda each: each.start < first.start + _EXCERPT_LENGTH - _LEAD_IN, following)


def _cut_before(text: str, position: int) -> int:
    """Sin partir una palabra, si se puede."""
    earliest = position - _LEAD_IN
    if earliest <= 0:
        return 0
    spaces = (place + 1 for place in range(earliest, position) if text[place].isspace())
    return next(spaces, earliest)


def _cut_after(text: str, position: int, latest: int) -> int:
    if latest >= len(text):
        return len(text)
    spaces = (place for place in range(latest, position, -1) if text[place].isspace())
    return next(spaces, latest)


def _split(text: str, start: int, end: int, mentions: Collection[_Mention]) -> Iterator[Fragment]:
    pending = _CUT if start > 0 else ""
    position = start
    for mention in mentions:
        before = pending + text[position : mention.start]
        if before:
            yield Fragment(before, is_match=False)
        yield Fragment(text[mention.start : mention.end], is_match=True)
        pending, position = "", mention.end
    rest = pending + text[position:end] + (_CUT if end < len(text) else "")
    if rest:
        yield Fragment(rest, is_match=False)
