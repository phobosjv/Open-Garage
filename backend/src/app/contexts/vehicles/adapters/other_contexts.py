"""Lo que otros contextos piden sobre los modelos y los coches (ARCH-R002).

Se usa dentro de su misma transaccion. Las une `container.py`.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from functools import cached_property

import sqlalchemy as sa
from sqlalchemy.orm import Session as DbSession
from sqlalchemy.orm import aliased

from app.contexts.vehicles.adapters.tables import VehicleModelRow, VehicleUnitRow
from app.contexts.vehicles.domain.values import comparable
from app.shared.search import SearchWord

_STILL_MADE = 9_999


class SqlVehicleNames:
    """Cumple el puerto `VehicleNames` de `documents`."""

    def __init__(self, db: DbSession) -> None:
        self._db = db

    def models_named(self, word: SearchWord) -> Sequence[str]:
        return [model_id for model_id, name in self._model_names if word.is_in(name)]

    def units_named(self, workshop_id: str, word: SearchWord) -> Sequence[str]:
        unit, model = VehicleUnitRow, VehicleModelRow
        query = sa.select(unit.id, unit.alias, _full_name(model)).join(
            model, model.id == unit.model_id
        )
        cars = self._db.execute(query.where(unit.workshop_id == workshop_id))
        return [unit_id for unit_id, alias, name in cars if word.is_in(alias) or word.is_in(name)]

    def models_made_in(self, year: int) -> Sequence[str]:
        model = VehicleModelRow
        was_made = sa.literal(year).between(model.year_from, _last_year(model))
        return self._db.scalars(sa.select(model.id).where(was_made)).all()

    def model_of(self, workshop_id: str, unit_id: str) -> str | None:
        unit = VehicleUnitRow
        query = sa.select(unit.model_id).where(unit.workshop_id == workshop_id, unit.id == unit_id)
        return self._db.scalar(query)

    def other_engines(self, model_id: str) -> Sequence[str] | None:
        chosen, other = VehicleModelRow, aliased(VehicleModelRow)
        if self._db.scalar(sa.select(chosen.id).where(chosen.id == model_id)) is None:
            return None
        query = sa.select(other.id).join(
            chosen,
            sa.and_(
                other.id != chosen.id,
                other.kind == chosen.kind,
                other.brand_key == chosen.brand_key,
                other.name_key == chosen.name_key,
                other.year_from <= _last_year(chosen),
                chosen.year_from <= _last_year(other),
            ),
        )
        return self._db.scalars(query.where(chosen.id == model_id)).all()

    def brand_of(self, model_id: str) -> str | None:
        model = VehicleModelRow
        return self._db.scalar(sa.select(model.brand_key).where(model.id == model_id))

    def brands_named(self, word: SearchWord) -> Sequence[str]:
        return [key for key, name in _listed_brands(self._db).items() if word.is_in(name)]

    @cached_property
    def _model_names(self) -> Sequence[tuple[str, str]]:
        """Una vez para todas las palabras: son miles."""
        model = VehicleModelRow
        return [
            (each[0], each[1]) for each in self._db.execute(sa.select(model.id, _full_name(model)))
        ]


class SqlVehicleBrands:
    """Cumple el puerto `VehicleBrands` de `documents`."""

    def __init__(self, db: DbSession) -> None:
        self._db = db

    def find(self, names: Collection[str]) -> Mapping[str, tuple[str, str]]:
        """Se escriba como se escriba, cuenta como la de la lista (VEH-R006)."""
        keys = {name: comparable(name) for name in names}
        listed = _listed_brands(self._db, set(keys.values()))
        return {name: (listed[key], key) for name, key in keys.items() if key in listed}


class SqlModelTitles:
    """Cumple el puerto `ModelTitles` de `ops`: el registro de administracion (SYS-R008)."""

    def __init__(self, db: DbSession) -> None:
        self._db = db

    def of(self, model_ids: Collection[str]) -> Mapping[str, str]:
        """Como en la lista de modelos de la web: «SEAT Ibiza, 1999 a 2002»."""
        model = VehicleModelRow
        query = sa.select(model.id, model.brand, model.name, model.year_from, model.year_to)
        rows = self._db.execute(query.where(model.id.in_(model_ids)))
        return {
            row.id: f"{row.brand} {row.name}, {_years(row.year_from, row.year_to)}" for row in rows
        }


def _years(year_from: int, year_to: int | None) -> str:
    if year_to is None:
        return f"desde {year_from}"
    return str(year_from) if year_from == year_to else f"{year_from} a {year_to}"


class SqlActiveCars:
    """Cumple el puerto `ActiveCars` de `documents`: lo archivado no avisa (DOC-R019)."""

    def __init__(self, db: DbSession) -> None:
        self._db = db

    def aliases(self, workshop_id: str) -> Mapping[str, str]:
        car = VehicleUnitRow
        query = sa.select(car.id, car.alias).where(
            car.workshop_id == workshop_id, car.is_archived.is_(False)
        )
        return dict(self._db.execute(query).all())


def _listed_brands(db: DbSession, keys: Collection[str] | None = None) -> Mapping[str, str]:
    """Como sale cada una en `GET /vehicle-brands`, por su forma de compararla."""
    model = VehicleModelRow
    query = sa.select(model.brand_key, sa.func.min(model.brand)).group_by(model.brand_key)
    if keys is not None:
        query = query.where(model.brand_key.in_(keys))
    return dict(db.execute(query).all())


def _full_name(model: type[VehicleModelRow]) -> sa.ColumnElement[str]:
    return model.brand + " " + model.name + " " + sa.func.coalesce(model.engine_code, "")


def _last_year(model: type[VehicleModelRow]) -> sa.ColumnElement[int]:
    """Sin ultimo ano, se sigue fabricando o no se sabe."""
    return sa.func.coalesce(model.year_to, _STILL_MADE)
