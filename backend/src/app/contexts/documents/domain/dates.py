"""Las dos fechas de un documento, y el aviso de lo que caduca (DOC-R017, DOC-R018)."""

from __future__ import annotations

from datetime import date, timedelta
from enum import StrEnum

from app.shared.errors import ValidationError

FIRST_DAY = date(1900, 1, 1)
LAST_DAY = date(2100, 12, 31)
# No se ajustan (DOC-R018).
NOTICE_DAYS = 30


class ExpiryNotice(StrEnum):
    EXPIRED = "expired"
    SOON = "soon"


class DateOutOfRangeError(ValidationError):
    def __init__(self, field: str) -> None:
        super().__init__("Escribe una fecha entre 1900 y 2100", {"fields": [field]})


class ExpiresBeforeIssuedError(ValidationError):
    def __init__(self, field: str) -> None:
        super().__init__(
            "Caduca antes de la fecha del documento. Revisa las dos", {"fields": [field]}
        )


def check_dates(issued_on: date | None, expires_on: date | None, blamed: str) -> None:
    """`blamed`: el campo que se senala si caduca antes de su fecha.

    Es el que acaba de llegar. Si llegan las dos, `expires_on`.
    """
    for field, day in (("issued_on", issued_on), ("expires_on", expires_on)):
        if day is not None and not FIRST_DAY <= day <= LAST_DAY:
            raise DateOutOfRangeError(field)
    if issued_on is not None and expires_on is not None and expires_on < issued_on:
        raise ExpiresBeforeIssuedError(blamed)


def last_noticed_day(today: date) -> date:
    """Lo que caduca hasta ese dia, incluido, avisa."""
    return today + timedelta(days=NOTICE_DAYS)


def notice_for(expires_on: date | None, today: date) -> ExpiryNotice | None:
    """Lo que caduca hoy aun vale: avisa como lo que caduca pronto (DOC-R018).

    Que otro documento lo tape, o que sea de otro taller, no se sabe aqui (DOC-R019).
    """
    if expires_on is None or expires_on > last_noticed_day(today):
        return None
    return ExpiryNotice.EXPIRED if expires_on < today else ExpiryNotice.SOON


def listed_notice(expires_on: date | None, today: date) -> ExpiryNotice:
    """De un documento de la lista de avisos, que por fuerza avisa."""
    notice = notice_for(expires_on, today)
    if notice is None:
        raise ValueError("Ese documento no avisa: no debia estar en la lista")
    return notice
