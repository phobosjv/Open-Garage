"""El texto de un documento, y como va su preparacion (ING-R002 a ING-R006).

El texto es tan privado como el documento: no sale al mostrar un objeto en un registro
(DATA-R002).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from app.shared.programs import Engine

MAX_PAGES = 5_000
# Sin contar el del OCR: ni con todas las paginas llenas se acerca.
MAX_TEXT_BYTES = 20 * 1024**2

_CHUNK_CHARACTERS = 3_000
_MIN_LETTERS = 20
_MAX_STRANGE_RATIO = 0.1
# Ordenes de control, los signos que cada letra se inventa y los que nadie ha podido leer.
_STRANGE = re.compile(
    r"[\x00-\x08\x0e-\x1f\x7f-\x9f\ue000-\uf8ff\ufff0-\uffff\U000f0000-\U0010ffff]"
)


class TextOrigin(StrEnum):
    NATIVE = "native"  # venia en el fichero
    OCR = "ocr"


class PreparationState(StrEnum):
    PENDING = "pending"
    READY = "ready"
    FAILED = "failed"


class Obstacle(StrEnum):
    """Lo que tiene el fichero para que no se pueda preparar."""

    DAMAGED = "damaged"
    PROTECTED = "protected"
    TOO_COMPLEX = "too_complex"


class PreparationFailedError(Exception):
    def __init__(self, obstacle: Obstacle, *, can_retry: bool = False) -> None:
        super().__init__(obstacle)
        self.obstacle = obstacle
        self.can_retry = can_retry


@dataclass(frozen=True)
class TextSource:
    origin: TextOrigin
    engine: Engine
    extracted_at: datetime


@dataclass(frozen=True, kw_only=True)
class PageText:
    """Una pagina o, en un TXT, un trozo. La posicion empieza en 1."""

    position: int
    text: str = field(default="", repr=False)
    # Sin origen, espera al OCR.
    source: TextSource | None = None
    # Falso si se ha intentado y no se ha podido: no se vuelve a probar (ING-R006).
    is_readable: bool = True


@dataclass(frozen=True, kw_only=True)
class PreparedText:
    """Todo lo que se saca de un documento la primera vez."""

    pages: Sequence[PageText]
    is_partial: bool = False
    has_pdf: bool = False

    @classmethod
    def of_pages(
        cls, texts: Iterable[str], source: TextSource, *, is_partial: bool = False
    ) -> PreparedText:
        """Las que no traen texto aprovechable esperan al OCR (ING-R002)."""
        pages = []
        size_bytes = 0
        for position, text in enumerate(texts, 1):
            if not is_usable(text):
                pages.append(PageText(position=position))
                continue
            size_bytes += len(text.encode())
            if size_bytes > MAX_TEXT_BYTES:
                return cls(pages=pages, is_partial=True)
            clean = _STRANGE.sub("", text).strip()
            pages.append(PageText(position=position, text=clean, source=source))
        return cls(pages=pages, is_partial=is_partial)

    @classmethod
    def of_text(cls, text: str, source: TextSource, *, is_partial: bool = False) -> PreparedText:
        """Un TXT no tiene paginas: se parte en trozos que, juntos, son el texto completo."""
        chunks = _split(text) if text.strip() else ()
        pages = [
            PageText(position=position, text=chunk, source=source)
            for position, chunk in enumerate(chunks, 1)
        ]
        return cls(pages=pages, is_partial=is_partial)

    @classmethod
    def of_photo(cls) -> PreparedText:
        return cls(pages=[PageText(position=1)])

    @property
    def has_text(self) -> bool:
        return any(page.text for page in self.pages)

    @property
    def has_unread_pages(self) -> bool:
        return any(page.source is None for page in self.pages)


def is_usable(text: str) -> bool:
    """Una pagina escaneada puede traer un pie de pagina, o letras que no significan nada."""
    visible = "".join(text.split())
    letters = sum(map(str.isalnum, visible))
    strange = len(_STRANGE.findall(visible))
    return letters >= _MIN_LETTERS and strange < len(visible) * _MAX_STRANGE_RATIO


def _split(text: str) -> Iterator[str]:
    """Sin partir palabras: una partida no se encontraria al buscar."""
    start = 0
    while start < len(text):
        end = start + _CHUNK_CHARACTERS
        if end < len(text):
            last_space = max(text.rfind(space, start, end) for space in "\n ")
            end = last_space + 1 if last_space > start else end
        yield text[start:end]
        start = end


@dataclass(frozen=True, kw_only=True)
class PreparationResult:
    """Lo que hay guardado de un documento, haya terminado o no."""

    has_text: bool = False
    is_partial: bool = False
    has_pdf: bool = False
    has_unread_pages: bool = False


@dataclass(frozen=True, kw_only=True)
class Preparation:
    """Lo que ve quien consulta el documento."""

    state: PreparationState
    reason: str | None
    has_text: bool
    is_partial: bool
    has_pdf: bool

    @classmethod
    def of(
        cls, state: PreparationState, reason: str | None, result: PreparationResult
    ) -> Preparation:
        """Si ha terminado y aun hay paginas sin leer, es que el OCR esta desactivado."""
        lacks_text = result.is_partial or result.has_unread_pages
        return cls(
            state=state,
            reason=reason,
            has_text=result.has_text,
            is_partial=state is PreparationState.READY and lacks_text,
            has_pdf=result.has_pdf,
        )
