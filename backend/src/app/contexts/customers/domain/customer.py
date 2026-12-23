"""Clientes de un taller, con los datos minimos (CUS-R001, ADR-0013).

Un error nunca repite lo escrito, y lo que identifica a la persona no sale al mostrar el
objeto en un registro (DATA-R002).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import NotRequired, TypedDict, Unpack

from app.shared.errors import NotFoundError, ValidationError
from app.shared.ids import new_id
from app.shared.text import one_line, several_lines

MAX_NAME_LENGTH = 80
MAX_NOTES_LENGTH = 2_000

_PHONE_SEPARATORS = re.compile(r"[\s.()-]")
_PHONE = re.compile(r"\+?[0-9]{6,15}")


class CustomerNotFoundError(NotFoundError):
    """El mismo aviso si no existe que si es de otro taller (WKS-R004)."""

    def __init__(self) -> None:
        super().__init__("No se encontró el cliente")


class NewCustomer(TypedDict):
    name: str
    phone: NotRequired[str | None]
    notes: NotRequired[str | None]


class CustomerChanges(TypedDict, total=False):
    """Lo que no esta no cambia. `None` vacia el dato. El taller no se puede cambiar."""

    name: str
    phone: str | None
    notes: str | None


def _valid_phone(text: str) -> str:
    phone = _PHONE_SEPARATORS.sub("", text)
    if not _PHONE.fullmatch(phone):
        raise ValidationError("El teléfono debe tener entre 6 y 15 cifras", {"fields": ["phone"]})
    return phone


def _valid_notes(text: str) -> str | None:
    return several_lines(text, "notes", "Las notas no pueden", MAX_NOTES_LENGTH)


@dataclass(frozen=True, kw_only=True)
class Customer:
    id: str
    workshop_id: str
    name: str = field(repr=False)
    phone: str | None = field(default=None, repr=False)
    notes: str | None = field(default=None, repr=False)
    created_at: datetime

    @classmethod
    def create(cls, workshop_id: str, now: datetime, **data: Unpack[NewCustomer]) -> Customer:
        return cls(id=new_id(), workshop_id=workshop_id, created_at=now, **data)._checked()

    def changed(self, changes: CustomerChanges) -> Customer:
        return replace(self, **changes)._checked()

    def _checked(self) -> Customer:
        return replace(
            self,
            name=one_line(self.name, "name", "El nombre", MAX_NAME_LENGTH),
            phone=None if self.phone is None else _valid_phone(self.phone),
            notes=None if self.notes is None else _valid_notes(self.notes),
        )
