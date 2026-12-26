"""Que copias se borran al rotar (OPS-R002). Es una excepcion a DATA-R005."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Sequence
from datetime import date, datetime, timedelta, tzinfo

from app.contexts.ops.domain.backup import Backup

RECENT_DAYS = 7
# Contando hoy. Un cliente borrado sale de todas las copias en este plazo (DATA-R014).
WINDOW_DAYS = 14


def backups_to_remove(backups: Collection[Backup], now: datetime, zone: tzinfo) -> Sequence[Backup]:
    """Las que sobran, la mas antigua primero. `now` y `zone` deciden que dia es hoy."""
    expired = [b for b in backups if b.expires_at is not None and b.expires_at <= now]
    kept = _rotating_to_keep([b for b in backups if b.rotates], now.astimezone(zone).date(), zone)
    rotated = [b for b in backups if b.rotates and b not in kept]
    return sorted([*expired, *rotated], key=lambda backup: backup.created_at)


def _rotating_to_keep(backups: Collection[Backup], today: date, zone: tzinfo) -> set[Backup]:
    """Todas las de los 7 dias mas recientes que tienen copia, y una de antes.

    Cuentan los dias con copia, no los del calendario: con el servidor apagado varias semanas,
    al volver no se pierden todas. De un dia anterior solo cuenta su ultima copia.
    """
    by_day: dict[date, list[Backup]] = defaultdict(list)
    for backup in backups:
        by_day[backup.day(zone)].append(backup)
    days = sorted(by_day, reverse=True)
    kept = {backup for day in days[:RECENT_DAYS] for backup in by_day[day]}
    first_day = today - timedelta(days=WINDOW_DAYS - 1)
    older = [day for day in days[RECENT_DAYS:] if day >= first_day]
    if older:
        kept.add(max(by_day[min(older)], key=lambda backup: backup.created_at))
    return kept
