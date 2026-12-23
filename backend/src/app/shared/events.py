"""Eventos de dominio in-process (ADR-0001).

Sincronos y sin broker. Un evento no devuelve valor: si se necesita respuesta,
es una llamada, no un evento.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import ClassVar, Protocol, cast


@dataclass(frozen=True)
class DomainEvent:
    """Evento base. Los concretos anaden sus propios campos."""

    name: ClassVar[str] = "domain_event"
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))


Handler = Callable[[DomainEvent], None]


class EventPublisher(Protocol):
    """Lo unico que ve quien avisa."""

    def publish(self, event: DomainEvent) -> None: ...


class EventBus:
    """Bus sincrono en memoria.

    Cada transaccion tiene el suyo: quien atiende un evento escribe en ella (ARCH-R010).
    """

    def __init__(self) -> None:
        self._handlers: dict[type[DomainEvent], list[Handler]] = defaultdict(list)

    def subscribe[Event: DomainEvent](
        self, event_type: type[Event], handler: Callable[[Event], None]
    ) -> None:
        # `publish` solo le pasa eventos de ese tipo, y eso no lo puede saber el compilador.
        self._handlers[event_type].append(cast(Handler, handler))

    def publish(self, event: DomainEvent) -> None:
        for handler in self._handlers[type(event)]:
            handler(event)
