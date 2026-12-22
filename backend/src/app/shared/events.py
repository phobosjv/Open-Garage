"""Eventos de dominio in-process (ADR-0001).

Sincronos y sin broker. Un evento no devuelve valor: si se necesita respuesta,
es una llamada, no un evento.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import ClassVar


@dataclass(frozen=True)
class DomainEvent:
    """Evento base. Los concretos anaden sus propios campos."""

    name: ClassVar[str] = "domain_event"
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))


Handler = Callable[[DomainEvent], None]


class EventBus:
    """Bus sincrono en memoria."""

    def __init__(self) -> None:
        self._handlers: dict[type[DomainEvent], list[Handler]] = defaultdict(list)

    def subscribe(self, event_type: type[DomainEvent], handler: Handler) -> None:
        self._handlers[event_type].append(handler)

    def publish(self, event: DomainEvent) -> None:
        for handler in self._handlers[type(event)]:
            handler(event)
