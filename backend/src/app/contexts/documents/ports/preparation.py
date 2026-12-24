"""Lo que hace falta para preparar los documentos y saber como van (ARCH-R003)."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Protocol

from app.contexts.documents.domain.document import Document
from app.contexts.documents.domain.preparation import PageText, PreparationResult, PreparedText
from app.shared.programs import Engine, StopRequested


class PreparationRepository(Protocol):
    """El texto de cada documento. Todo menos `find` exige el taller (WKS-R003)."""

    def find(self, document_id: str) -> Document | None:
        """Solo para el worker, que no tiene sesion de la que tomar el taller."""

    def results(
        self, workshop_id: str, document_ids: Collection[str]
    ) -> Mapping[str, PreparationResult]:
        """Solo de los que ve el taller, y solo si ya hay algo guardado."""

    def replace(self, workshop_id: str, document_id: str, result: PreparedText) -> bool:
        """Sustituye todo lo que hubiera. Falso si el documento ya no existe."""

    def next_unread(self, workshop_id: str, document_id: str) -> int | None:
        """La primera pagina que espera al OCR."""

    def save_page(self, workshop_id: str, document_id: str, page: PageText) -> bool:
        """Falso si el documento ya no existe."""

    def forget_unreadable(self, workshop_id: str, document_id: str) -> bool:
        """Vuelven a esperar al OCR. Falso si no habia ninguna."""


class Progress(Protocol):
    @property
    def state(self) -> str:
        """Uno de los valores de `PreparationState`."""

    @property
    def reason(self) -> str | None:
        """Por que fallo el ultimo intento."""


class PreparationQueue(Protocol):
    """La cola. Es de `jobs`: aqui solo se pregunta por unos documentos concretos."""

    def progress(self, document_ids: Collection[str]) -> Mapping[str, Progress]:
        """Uno por documento, tambien si no tiene ningun trabajo."""

    def retry_failed(self, document_id: str, now: datetime) -> None: ...


class DerivedFiles(Protocol):
    """Las versiones en PDF. Se pueden volver a crear (ING-R001)."""

    def save(self, document_id: str, pdf: Path) -> None:
        """Sustituye al que hubiera, de una vez. Lanza StorageFullError si queda poco sitio."""

    def locate(self, document_id: str) -> Path: ...

    def delete(self, document_id: str) -> None:
        """No falla si no lo habia."""


@dataclass(frozen=True, kw_only=True)
class PdfTexts:
    """Uno por pagina, tal como vienen."""

    texts: Sequence[str] = field(repr=False)
    engine: Engine
    has_more: bool = False


class PdfReader(Protocol):
    def page_texts(self, pdf: Path, stop_requested: StopRequested) -> PdfTexts:
        """Como mucho, las primeras 5.000. Lanza PreparationFailedError si no se puede abrir."""

    def draw_page(self, pdf: Path, number: int, image: Path, stop_requested: StopRequested) -> None:
        """En gris, para el OCR. Si no puede con ella, ProgramFailedError."""


class PhotoReader(Protocol):
    def straighten(self, photo: Path, image: Path, stop_requested: StopRequested) -> None:
        """Una copia en gris y derecha, para el OCR. Lanza PreparationFailedError si esta danada."""


class OfficeConverter(Protocol):
    def to_pdf(self, source: Path, pdf: Path, stop_requested: StopRequested) -> None:
        """Un PDF completo o ninguno. Lanza PreparationFailedError si no puede con el documento."""
