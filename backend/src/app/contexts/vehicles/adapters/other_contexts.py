"""Lo que otros contextos piden sobre los modelos y los coches (ARCH-R002).

Se usa dentro de su misma transaccion. Las une `container.py`.
"""

from __future__ import annotations

from collections.abc import Sequence
from functools import cached_property

import sqlalchemy as sa
from sqlalchemy.orm import Session as DbSession
from sqlalchemy.orm import aliased

from app.contexts.vehicles.adapters.tables import VehicleModelRow, VehicleUnitRow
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

    @cached_property
    def _model_names(self) -> Sequence[tuple[str, str]]:
        """Una vez para todas las palabras: son miles."""
        model = VehicleModelRow
        return [
            (each[0], each[1]) for each in self._db.execute(sa.select(model.id, _full_name(model)))
        ]


def _full_name(model: type[VehicleModelRow]) -> sa.ColumnElement[str]:
    return model.brand + " " + model.name + " " + sa.func.coalesce(model.engine_code, "")


def _last_year(model: type[VehicleModelRow]) -> sa.ColumnElement[int]:
    """Sin ultimo ano, se sigue fabricando o no se sabe."""
    return sa.func.coalesce(model.year_to, _STILL_MADE)
