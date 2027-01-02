"""Modelos de vehiculo, comunes a todos los talleres (VEH-R003, VEH-R005 y VEH-R006)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from typing import NotRequired, TypedDict, Unpack

from app.contexts.vehicles.domain.values import FIRST_YEAR, ensure_between, invalid, valid_name
from app.shared.errors import ConflictError, NotFoundError, ValidationError
from app.shared.ids import new_id
from app.shared.text import comparable


class ModelNotFoundError(NotFoundError):
    def __init__(self) -> None:
        super().__init__("No se encontró el modelo")


class ModelAlreadyExistsError(ConflictError):
    """Un modelo es comun: decir cual es no revela nada de otro taller."""

    def __init__(self, existing_id: str | None = None) -> None:
        details: dict[str, object] = {} if existing_id is None else {"existing_id": existing_id}
        super().__init__("Ese modelo ya existe", details)


class ChosenModelNotFoundError(ValidationError):
    """El que se elige para un coche no existe. `field` es donde se elige."""

    def __init__(self, field: str = "model_id") -> None:
        super().__init__("El modelo elegido no existe", {"fields": [field]})


class VehicleKind(StrEnum):
    CAR = "car"
    MOTORCYCLE = "motorcycle"
    VAN = "van"


class Fuel(StrEnum):
    PETROL = "petrol"
    DIESEL = "diesel"
    HYBRID = "hybrid"
    ELECTRIC = "electric"
    OTHER = "other"


class NewModel(TypedDict):
    kind: VehicleKind
    brand: str
    name: str
    year_from: int
    year_to: NotRequired[int | None]
    fuel: Fuel
    displacement_cc: NotRequired[int | None]
    power_cv: NotRequired[int | None]
    engine_code: NotRequired[str | None]


class ModelChanges(TypedDict, total=False):
    """Lo que no esta no cambia. `None` vacia el dato."""

    kind: VehicleKind
    brand: str
    name: str
    year_from: int
    year_to: int | None
    fuel: Fuel
    displacement_cc: int | None
    power_cv: int | None
    engine_code: str | None


@dataclass(frozen=True, kw_only=True)
class VehicleModel:
    id: str
    kind: VehicleKind
    brand: str
    name: str
    year_from: int
    year_to: int | None = None  # None: se sigue fabricando, o no se sabe
    fuel: Fuel
    displacement_cc: int | None = None
    power_cv: int | None = None
    engine_code: str | None = None

    @classmethod
    def create(cls, now: datetime, **data: Unpack[NewModel]) -> VehicleModel:
        return cls(id=new_id(), **data)._checked(now)

    def changed(self, changes: ModelChanges, now: datetime) -> VehicleModel:
        """El resultado se comprueba entero: un cambio puede invalidar otro dato."""
        return replace(self, **changes)._checked(now)

    @property
    def brand_key(self) -> str:
        return comparable(self.brand)

    @property
    def name_key(self) -> str:
        return comparable(self.name)

    @property
    def engine_code_key(self) -> str | None:
        return None if self.engine_code is None else comparable(self.engine_code)

    @property
    def identity_key(self) -> str:
        """Dos modelos con la misma son el mismo. El tipo no cuenta (VEH-R003)."""
        parts = (
            self.brand_key,
            self.name_key,
            self.year_from,
            self.year_to,
            self.fuel.value,
            self.displacement_cc,
            self.power_cv,
            self.engine_code_key,
        )
        return "|".join("" if part is None else str(part) for part in parts)

    def _checked(self, now: datetime) -> VehicleModel:
        brand = valid_name(self.brand, "brand", "La marca", 40)
        name = valid_name(self.name, "name", "El nombre", 60)
        self._ensure_years(next_year=now.year + 1)
        ensure_between(self.displacement_cc, "displacement_cc", "La cilindrada", 20, 10_000)
        ensure_between(self.power_cv, "power_cv", "La potencia", 1, 2_000)
        code = self.engine_code
        if code is not None:
            code = valid_name(code, "engine_code", "El código de motor", 20).upper()
        self._ensure_engine()
        return replace(self, brand=brand, name=name, engine_code=code)

    def _ensure_years(self, next_year: int) -> None:
        ensure_between(self.year_from, "year_from", "El primer año", FIRST_YEAR, next_year)
        if self.year_to is not None and self.year_to < self.year_from:
            raise invalid("El último año no puede ser anterior al primero", "year_to")
        ensure_between(self.year_to, "year_to", "El último año", FIRST_YEAR, next_year)

    def _ensure_engine(self) -> None:
        is_electric = self.fuel is Fuel.ELECTRIC
        if is_electric and self.displacement_cc is not None:
            raise invalid("Un vehículo eléctrico no tiene cilindrada", "displacement_cc")
        if self.engine_code is not None:
            return
        if is_electric and self.power_cv is None:
            raise invalid("Indica el código de motor o la potencia", "power_cv")
        needed = {"displacement_cc": self.displacement_cc, "power_cv": self.power_cv}
        missing = [field for field, value in needed.items() if value is None]
        if missing and not is_electric:
            raise invalid("Indica el código de motor, o la cilindrada y la potencia", *missing)
