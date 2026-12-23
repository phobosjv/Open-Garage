"""De que avisa `documents` a los demas. No sabe quien lo atiende (ARCH-R002)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

from app.shared.events import DomainEvent


@dataclass(frozen=True, kw_only=True)
class DocumentIngested(DomainEvent):
    """Se ha subido un documento. Va en la misma transaccion que lo guarda (ARCH-R010)."""

    name: ClassVar[str] = "document.ingested"
    document_id: str
