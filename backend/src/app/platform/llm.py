"""Puerto del modelo de lenguaje (ADR-0006).

ARCH-R008: si la IA esta desactivada o no responde, el adaptador informa de la
indisponibilidad y la aplicacion sigue funcionando. Ningun caso de uso del MVP
invoca este puerto.

SEC-R014 y ADR-0011: el modelo local es el predeterminado. Un proveedor externo solo
se usa si el administrador lo activa, y nunca como sustituto automatico del local.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ChatMessage:
    role: str
    content: str


class LLMPort(Protocol):
    def is_available(self) -> bool: ...

    def chat(self, messages: Sequence[ChatMessage]) -> str: ...

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...
