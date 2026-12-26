"""Cuando toca la copia diaria (OPS-R001)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo

from app.contexts.ops.domain.backup import Backup, BackupOrigin


@dataclass(frozen=True)
class DailySchedule:
    """La hora es la del servidor: la que ve quien administra."""

    hour: int
    zone: tzinfo

    def __post_init__(self) -> None:
        if not 0 <= self.hour <= 23:
            raise ValueError("La hora de la copia diaria va de 0 a 23")

    def is_due(self, now: datetime, last_daily: Backup | None) -> bool:
        """Ya ha pasado la hora y hoy no hay diaria.

        Asi, si a esa hora el servidor estaba apagado, se hace al arrancar. Y con varios dias
        apagado se hace una sola.
        """
        if last_daily is not None and last_daily.origin is not BackupOrigin.DAILY:
            raise ValueError("Solo cuenta la ultima copia diaria")
        local_now = now.astimezone(self.zone)
        if local_now.hour < self.hour:
            return False
        return last_daily is None or last_daily.day(self.zone) < local_now.date()

    def next_at(self, now: datetime, last_daily: Backup | None) -> datetime:
        """Cuando se hara la proxima, en UTC. Si ya toca, ahora."""
        if self.is_due(now, last_daily):
            return now.astimezone(UTC)
        today = now.astimezone(self.zone).date()
        done_today = last_daily is not None and last_daily.day(self.zone) >= today
        return self._at(today + timedelta(days=1) if done_today else today)

    def _at(self, day: date) -> datetime:
        return datetime.combine(day, time(self.hour), tzinfo=self.zone).astimezone(UTC)
