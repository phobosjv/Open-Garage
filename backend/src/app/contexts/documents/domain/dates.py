"""Las dos fechas de un documento: la suya y cuando caduca o toca la siguiente (DOC-R017)."""

from __future__ import annotations

from datetime import date

from app.shared.errors import ValidationError

FIRST_DAY = date(1900, 1, 1)
LAST_DAY = date(2100, 12, 31)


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
