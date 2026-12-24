"""Repositorios de `vehicles` sobre SQLite. Devuelven entidades de dominio (ARCH-R007).

Las columnas `*_key` guardan los textos sin mayusculas, tildes ni signos. Solo existen aqui:
sirven para comparar, buscar y ordenar (VEH-R006).
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import asdict

import sqlalchemy as sa
from sqlalchemy.orm import Session as DbSession

from app.contexts.vehicles.adapters.tables import VehicleModelRow, VehicleUnitRow
from app.contexts.vehicles.domain.values import comparable
from app.contexts.vehicles.domain.vehicle_model import (
    ChosenModelNotFoundError,
    Fuel,
    ModelAlreadyExistsError,
    ModelNotFoundError,
    VehicleKind,
    VehicleModel,
)
from app.contexts.vehicles.domain.vehicle_unit import (
    ChosenCustomerNotFoundError,
    UnitNotFoundError,
    VehicleUnit,
    VinTakenError,
)
from app.contexts.vehicles.ports.repositories import (
    ModelFilters,
    ModelReplacement,
    UnitFilters,
    VehicleDocuments,
    VehicleModelRepository,
    VehiclesTransaction,
    VehicleUnitRepository,
)
from app.platform.audit import SqlAuditLog
from app.platform.db import fetch_page, rejection_as, store_transaction
from app.shared.audit import AuditLog
from app.shared.errors import ConflictError
from app.shared.pagination import Page, PagedResult
from app.shared.search import SearchWord, mention_all

_FOREIGN_KEY = "FOREIGN KEY constraint failed"


def _model_is_new() -> AbstractContextManager[None]:
    reason = "UNIQUE constraint failed: vehicle_model.identity_key"
    return rejection_as(ModelAlreadyExistsError(), reason)


def _vin_is_free() -> AbstractContextManager[None]:
    reason = "UNIQUE constraint failed: vehicle_unit.workshop_id, vehicle_unit.vin"
    return rejection_as(VinTakenError(), reason)


def _model_exists() -> AbstractContextManager[None]:
    return rejection_as(ChosenModelNotFoundError(), _FOREIGN_KEY)


def _to_model(row: VehicleModelRow) -> VehicleModel:
    return VehicleModel(
        id=row.id,
        kind=VehicleKind(row.kind),
        brand=row.brand,
        name=row.name,
        year_from=row.year_from,
        year_to=row.year_to,
        fuel=Fuel(row.fuel),
        displacement_cc=row.displacement_cc,
        power_cv=row.power_cv,
        engine_code=row.engine_code,
    )


def _to_values(model: VehicleModel) -> dict[str, object]:
    return {
        **asdict(model),
        "brand_key": model.brand_key,
        "name_key": model.name_key,
        "engine_code_key": model.engine_code_key,
        "identity_key": model.identity_key,
    }


def _to_unit(row: VehicleUnitRow) -> VehicleUnit:
    return VehicleUnit(
        id=row.id,
        workshop_id=row.workshop_id,
        model_id=row.model_id,
        alias=row.alias,
        plate=row.plate,
        vin=row.vin,
        year=row.year,
        mileage_km=row.mileage_km,
        color=row.color,
        notes=row.notes,
        customer_id=row.customer_id,
        photo_path=row.photo_path,
        is_archived=row.is_archived,
        created_at=row.created_at,
    )


def _mentions(word: str) -> sa.ColumnElement[bool]:
    """Un signo suelto queda vacio y no descarta nada."""
    key = comparable(word)
    names = (VehicleModelRow.brand_key, VehicleModelRow.name_key, VehicleModelRow.engine_code_key)
    return sa.or_(*(name.contains(key, autoescape=True) for name in names))


def _known_by(unit: VehicleUnitRow, model: VehicleModelRow) -> tuple[str | None, ...]:
    """En las notas se apunta el bastidor de los coches antiguos (VEH-R002)."""
    own = (unit.alias, unit.plate, unit.vin, unit.notes)
    return (*own, model.brand, model.name, model.engine_code)


class SqlVehicleModelRepository:
    def __init__(self, db: DbSession) -> None:
        self._db = db

    def list_page(self, filters: ModelFilters, page: Page) -> PagedResult[VehicleModel]:
        row = VehicleModelRow
        query = sa.select(row).where(*(_mentions(word) for word in filters.text.split()))
        if filters.brand is not None:
            query = query.where(row.brand_key == comparable(filters.brand))
        if filters.kind is not None:
            query = query.where(row.kind == filters.kind)
        # La ultima no se repite: sin ella habria empates.
        order = (row.brand_key, row.name_key, row.year_from, row.identity_key)
        return fetch_page(self._db, query.order_by(*order), page, _to_model)

    def list_brands(self, page: Page) -> PagedResult[str]:
        key = VehicleModelRow.brand_key
        query = sa.select(sa.func.min(VehicleModelRow.brand)).group_by(key).order_by(key)
        return fetch_page(self._db, query, page, str)

    def get(self, model_id: str) -> VehicleModel | None:
        return self._find(VehicleModelRow.id == model_id)

    def find_same(self, model: VehicleModel) -> VehicleModel | None:
        return self._find(VehicleModelRow.identity_key == model.identity_key)

    def find_brand(self, brand: str) -> str | None:
        same = VehicleModelRow.brand_key == comparable(brand)
        return self._db.scalar(sa.select(VehicleModelRow.brand).where(same).limit(1))

    def add(self, model: VehicleModel) -> None:
        with _model_is_new():
            self._db.execute(sa.insert(VehicleModelRow).values(**_to_values(model)))

    def update(self, model: VehicleModel) -> None:
        query = sa.update(VehicleModelRow).where(VehicleModelRow.id == model.id)
        returning = query.values(**_to_values(model)).returning(VehicleModelRow.id)
        with _model_is_new():
            changed = self._db.scalar(returning)
        if changed is None:
            raise ModelNotFoundError

    def rename_brand(self, brand: str) -> None:
        same = VehicleModelRow.brand_key == comparable(brand)
        self._db.execute(sa.update(VehicleModelRow).where(same).values(brand=brand))

    def delete(self, model_id: str) -> None:
        query = sa.delete(VehicleModelRow).where(VehicleModelRow.id == model_id)
        with rejection_as(self._in_use(model_id), _FOREIGN_KEY):
            deleted = self._db.scalar(query.returning(VehicleModelRow.id))
        if deleted is None:
            raise ModelNotFoundError

    def _in_use(self, model_id: str) -> ConflictError:
        """SQLite no dice que clave ajena ha fallado: si no hay coches, son documentos."""
        cars = sa.exists().where(VehicleUnitRow.model_id == model_id)
        users = "coches" if self._db.scalar(sa.select(cars)) else "documentos"
        return ConflictError(
            f"Hay {users} de este modelo. Elige otro para ellos antes de borrarlo",
            {"fields": ["replacement_id"]},
        )

    def _find(self, condition: sa.ColumnElement[bool]) -> VehicleModel | None:
        row = self._db.scalar(sa.select(VehicleModelRow).where(condition))
        return None if row is None else _to_model(row)


class SqlVehicleUnitRepository:
    """Toda consulta lleva el taller (WKS-R003)."""

    def __init__(self, db: DbSession) -> None:
        self._db = db

    def list_page(
        self, workshop_id: str, filters: UnitFilters, page: Page
    ) -> PagedResult[VehicleUnit]:
        row = VehicleUnitRow
        query = sa.select(row).where(
            row.workshop_id == workshop_id, row.is_archived == filters.is_archived
        )
        if filters.model_id is not None:
            query = query.where(row.model_id == filters.model_id)
        if filters.customer_id is not None:
            query = query.where(row.customer_id == filters.customer_id)
        order = (sa.collate(row.alias, "NOCASE"), row.alias, row.id)
        return fetch_page(self._db, query.order_by(*order), page, _to_unit)

    def search(
        self, workshop_id: str, words: Collection[SearchWord], page: Page
    ) -> PagedResult[VehicleUnit]:
        """Se miran todos los del taller: son pocos, y no hay que guardar otra copia."""
        unit, model = VehicleUnitRow, VehicleModelRow
        query = sa.select(unit, model).join(model, model.id == unit.model_id)
        order = (unit.is_archived, sa.collate(unit.alias, "NOCASE"), unit.alias, unit.id)
        rows = self._db.execute(query.where(unit.workshop_id == workshop_id).order_by(*order))
        found = [car for car, its_model in rows if mention_all(_known_by(car, its_model), words)]
        shown = found[page.offset : page.offset + page.limit]
        return PagedResult([_to_unit(row) for row in shown], len(found))

    def get(self, workshop_id: str, unit_id: str) -> VehicleUnit | None:
        return self._find(workshop_id, VehicleUnitRow.id == unit_id)

    def find_by_vin(self, workshop_id: str, vin: str) -> VehicleUnit | None:
        return self._find(workshop_id, VehicleUnitRow.vin == vin)

    def add(self, unit: VehicleUnit) -> None:
        with _vin_is_free(), self._references_exist(unit):
            self._db.execute(sa.insert(VehicleUnitRow).values(**asdict(unit)))

    def update(self, unit: VehicleUnit) -> None:
        query = sa.update(VehicleUnitRow).where(
            VehicleUnitRow.workshop_id == unit.workshop_id, VehicleUnitRow.id == unit.id
        )
        with _vin_is_free(), self._references_exist(unit):
            changed = self._db.scalar(query.values(**asdict(unit)).returning(VehicleUnitRow.id))
        if changed is None:
            raise UnitNotFoundError

    def delete(self, workshop_id: str, unit_id: str) -> None:
        query = sa.delete(VehicleUnitRow).where(
            VehicleUnitRow.workshop_id == workshop_id, VehicleUnitRow.id == unit_id
        )
        if self._db.scalar(query.returning(VehicleUnitRow.id)) is None:
            raise UnitNotFoundError

    @contextmanager
    def _references_exist(self, unit: VehicleUnit) -> Iterator[None]:
        """SQLite no dice que clave ajena ha fallado: si el modelo existe, es el cliente.

        No puede ser el taller, que sale de la sesion.
        """
        try:
            with rejection_as(ChosenCustomerNotFoundError(), _FOREIGN_KEY):
                yield
        except ChosenCustomerNotFoundError as rejection:
            model = sa.select(VehicleModelRow.id).where(VehicleModelRow.id == unit.model_id)
            if self._db.scalar(model) is None:
                raise ChosenModelNotFoundError from rejection
            raise

    def _find(self, workshop_id: str, condition: sa.ColumnElement[bool]) -> VehicleUnit | None:
        query = sa.select(VehicleUnitRow).where(VehicleUnitRow.workshop_id == workshop_id)
        row = self._db.scalar(query.where(condition))
        return None if row is None else _to_unit(row)


class SqlModelReplacement:
    def __init__(self, db: DbSession) -> None:
        self._db = db

    def replace_model(self, model_id: str, replacement_id: str) -> None:
        query = sa.update(VehicleUnitRow).where(VehicleUnitRow.model_id == model_id)
        with _model_exists():
            self._db.execute(query.values(model_id=replacement_id))


class SqlCustomerVehicles:
    """Cumple el puerto `CustomerVehicles` de `customers`. Los une `container.py` (ARCH-R002)."""

    def __init__(self, db: DbSession) -> None:
        self._db = db

    def release(self, workshop_id: str, customer_id: str) -> None:
        query = sa.update(VehicleUnitRow).where(
            VehicleUnitRow.workshop_id == workshop_id, VehicleUnitRow.customer_id == customer_id
        )
        self._db.execute(query.values(customer_id=None))


class SqlVehiclesStore:
    def __init__(self, db: DbSession, documents: VehicleDocuments) -> None:
        self.models: VehicleModelRepository = SqlVehicleModelRepository(db)
        self.units: VehicleUnitRepository = SqlVehicleUnitRepository(db)
        self.replacement: ModelReplacement = SqlModelReplacement(db)
        self.documents = documents
        self.audit: AuditLog = SqlAuditLog(db)


def vehicles_transaction(
    open_session: Callable[[], AbstractContextManager[DbSession]],
    documents_of: Callable[[DbSession], VehicleDocuments],
) -> VehiclesTransaction:
    """Los documentos los pone `container.py`: este contexto no puede importarlos (ARCH-R002)."""
    return store_transaction(open_session, lambda db: SqlVehiclesStore(db, documents_of(db)))
