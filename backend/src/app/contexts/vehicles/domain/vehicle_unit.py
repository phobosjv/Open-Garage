"""Coches de un taller, privados (VEH-R001, VEH-R002, VEH-R004, VEH-R008, VEH-R009 y CUS-R002)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import NotRequired, TypedDict, Unpack

from app.contexts.vehicles.domain.values import FIRST_YEAR, ensure_between, invalid, valid_text
from app.shared.errors import ConflictError, NotFoundError, ValidationError
from app.shared.ids import new_id
from app.shared.text import several_lines

MAX_PLATE_LENGTH = 15
MAX_NOTES_LENGTH = 2_000
MAX_MILEAGE_KM = 9_999_999

_VIN = re.compile(r"[A-HJ-NPR-Z0-9]{17}")


class UnitNotFoundError(NotFoundError):
    """El mismo aviso si no existe que si es de otro taller (WKS-R004)."""

    def __init__(self) -> None:
        super().__init__("No se encontró el coche")


class VinTakenError(ConflictError):
    """Solo se compara dentro del taller: de otro no se dice nada (WKS-R004)."""

    def __init__(self, existing: VehicleUnit | None = None) -> None:
        message, details = "Ya tienes un coche con ese VIN", {"fields": ["vin"]}
        if existing is None:
            super().__init__(message, {**details})
            return
        archived = ", pero está archivado" if existing.is_archived else ""
        super().__init__(message + archived, {**details, "existing_id": existing.id})


class ChosenCustomerNotFoundError(ValidationError):
    """El mismo aviso si no existe que si es de otro taller (WKS-R004)."""

    def __init__(self) -> None:
        super().__init__("El cliente elegido no existe", {"fields": ["customer_id"]})


class NewUnit(TypedDict):
    alias: str
    model_id: str
    plate: NotRequired[str | None]
    vin: NotRequired[str | None]
    year: NotRequired[int | None]
    mileage_km: NotRequired[int | None]
    color: NotRequired[str | None]
    notes: NotRequired[str | None]
    customer_id: NotRequired[str | None]


class UnitChanges(TypedDict, total=False):
    """Lo que no esta no cambia. `None` vacia el dato. El taller no se puede cambiar."""

    alias: str
    model_id: str
    plate: str | None
    vin: str | None
    year: int | None
    mileage_km: int | None
    color: str | None
    notes: str | None
    customer_id: str | None
    is_archived: bool


def _without_separators(text: str) -> str:
    return re.sub(r"[\s-]", "", text).upper()


def _valid_plate(text: str) -> str:
    plate = _without_separators(text)
    if len(plate) > MAX_PLATE_LENGTH or not plate.isalnum():
        raise invalid(
            f"La matrícula debe tener entre 1 y {MAX_PLATE_LENGTH} letras o números", "plate"
        )
    return plate


def _valid_vin(text: str) -> str:
    vin = _without_separators(text)
    if not _VIN.fullmatch(vin):
        raise invalid("El VIN debe tener 17 letras o números, sin I, O ni Q", "vin")
    return vin


def _valid_notes(text: str) -> str | None:
    return several_lines(text, "notes", "Las notas no pueden", MAX_NOTES_LENGTH)


@dataclass(frozen=True, kw_only=True)
class VehicleUnit:
    """Lo que identifica al coche no sale al mostrar el objeto en un registro (DATA-R002)."""

    id: str
    workshop_id: str
    model_id: str
    alias: str = field(repr=False)
    plate: str | None = field(default=None, repr=False)
    vin: str | None = field(default=None, repr=False)
    year: int | None = None
    mileage_km: int | None = None
    color: str | None = None
    notes: str | None = field(default=None, repr=False)
    customer_id: str | None = None
    photo_path: str | None = None
    is_archived: bool = False
    created_at: datetime

    @classmethod
    def create(cls, workshop_id: str, now: datetime, **data: Unpack[NewUnit]) -> VehicleUnit:
        return cls(id=new_id(), workshop_id=workshop_id, created_at=now, **data)._checked(now)

    def changed(self, changes: UnitChanges, now: datetime) -> VehicleUnit:
        return replace(self, **changes)._checked(now)

    def with_photo(self, path: str | None) -> VehicleUnit:
        return replace(self, photo_path=path)

    def ensure_deletable(self) -> None:
        """Dos pasos para perder un coche: archivarlo y eliminarlo (VEH-R008)."""
        if not self.is_archived:
            raise ConflictError("Archiva el coche antes de eliminarlo")

    def _checked(self, now: datetime) -> VehicleUnit:
        ensure_between(self.year, "year", "El año", FIRST_YEAR, now.year + 1)
        ensure_between(self.mileage_km, "mileage_km", "El número de kilómetros", 0, MAX_MILEAGE_KM)
        return replace(
            self,
            alias=valid_text(self.alias, "alias", "El alias", 60),
            plate=None if self.plate is None else _valid_plate(self.plate),
            vin=None if self.vin is None else _valid_vin(self.vin),
            color=None if self.color is None else valid_text(self.color, "color", "El color", 40),
            notes=None if self.notes is None else _valid_notes(self.notes),
        )
