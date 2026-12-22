"""Bus de eventos in-process (ADR-0001)."""

from __future__ import annotations

from dataclasses import dataclass

from app.shared.events import DomainEvent, EventBus
from app.shared.ids import new_id


@dataclass(frozen=True)
class SampleEvent(DomainEvent):
    value: str = ""


def test_event_reaches_only_its_subscribers() -> None:
    bus = EventBus()
    sample: list[DomainEvent] = []
    base: list[DomainEvent] = []
    bus.subscribe(SampleEvent, sample.append)
    bus.subscribe(DomainEvent, base.append)
    event = SampleEvent(value="a")

    bus.publish(event)

    assert sample == [event]
    assert base == []


def test_event_without_subscribers_is_ignored() -> None:
    EventBus().publish(SampleEvent())


def test_new_ids_are_unique() -> None:
    assert new_id() != new_id()
