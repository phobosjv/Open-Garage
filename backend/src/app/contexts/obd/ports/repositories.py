"""Lo que `obd` necesita guardar y como lo pide (ARCH-R003, obd_contracts.md)."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Protocol

from app.contexts.obd.domain.note import TroubleCodeNote
from app.contexts.obd.domain.query import CodeQuery
from app.contexts.obd.domain.trouble_code import CodeSummary, TroubleCode
from app.contexts.obd.domain.values import CodeKey
from app.shared.audit import AuditLog
from app.shared.pagination import Page, PagedResult


class TroubleCodeRepository(Protocol):
    """Comun a todos los talleres. `update` y `delete` lanzan NotFoundError si no existe."""

    def search(self, query: CodeQuery, page: Page) -> PagedResult[CodeSummary]:
        """Por codigo y, con el mismo, primero el generico y despues por marca."""

    def get(self, code_id: str) -> TroubleCode | None: ...
    def find(self, key: CodeKey) -> TroubleCode | None: ...
    def add(self, trouble_code: TroubleCode) -> None:
        """Si ya hay uno con el mismo codigo y marca, TroubleCodeExistsError (OBD-R002)."""

    def update(self, trouble_code: TroubleCode) -> None:
        """El codigo y la marca no cambian (OBD-R002)."""

    def delete(self, code_id: str) -> None:
        """Las notas de los talleres se quedan (OBD-R006)."""


class TroubleCodeNoteRepository(Protocol):
    """Exige el taller, como argumento o dentro de la nota (WKS-R003).

    `update` y `delete` lanzan NotFoundError si no existe o es de otro taller.
    """

    def list_page(self, workshop_id: str, key: CodeKey, page: Page) -> PagedResult[TroubleCodeNote]:
        """De la mas antigua a la mas reciente."""

    def get(self, workshop_id: str, note_id: str) -> TroubleCodeNote | None: ...
    def add(self, note: TroubleCodeNote) -> None: ...
    def update(self, note: TroubleCodeNote) -> None: ...
    def delete(self, workshop_id: str, note_id: str) -> None: ...


class ObdStore(Protocol):
    """Todo dentro de una misma transaccion (DATA-R009)."""

    codes: TroubleCodeRepository
    notes: TroubleCodeNoteRepository
    audit: AuditLog


ObdTransaction = Callable[[], AbstractContextManager[ObdStore]]
