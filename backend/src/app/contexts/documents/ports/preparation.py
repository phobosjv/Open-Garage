"""Lo que hace falta para preparar los documentos y saber como van (ARCH-R003)."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from datetime import datetime
from typing import Protocol

from app.contexts.documents.domain.document import Document
from app.contexts.documents.domain.preparation import PageText, PreparationResult, PreparedText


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
