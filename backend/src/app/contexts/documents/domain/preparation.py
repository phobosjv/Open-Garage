"""El texto de un documento, y como va su preparacion (ING-R002 a ING-R006).

El texto es tan privado como el documento: no sale al mostrar un objeto en un registro
(DATA-R002).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class TextOrigin(StrEnum):
    NATIVE = "native"  # venia en el fichero
    OCR = "ocr"


class PreparationState(StrEnum):
    PENDING = "pending"
    READY = "ready"
    FAILED = "failed"


@dataclass(frozen=True)
class Engine:
    """El programa que ha sacado el texto (DATA-R004)."""

    name: str
    version: str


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

    @property
    def has_text(self) -> bool:
        return any(page.text for page in self.pages)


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
