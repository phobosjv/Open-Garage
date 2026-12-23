"""Consultar, crear, corregir y borrar modelos, comunes a todos los talleres (VEH-R005)."""

from __future__ import annotations

from dataclasses import replace
from typing import Unpack

from app.contexts.vehicles.domain.vehicle_model import (
    ChosenModelNotFoundError,
    ModelAlreadyExistsError,
    ModelChanges,
    ModelNotFoundError,
    NewModel,
    VehicleModel,
)
from app.contexts.vehicles.ports.repositories import (
    ModelFilters,
    VehiclesStore,
    VehiclesTransaction,
)
from app.shared.audit import AuditEntry
from app.shared.clock import Clock
from app.shared.errors import ValidationError
from app.shared.pagination import Page, PagedResult
from app.shared.principal import Principal, Role


class Models:
    def __init__(self, write: VehiclesTransaction, read: VehiclesTransaction, clock: Clock) -> None:
        self._write = write
        self._read = read
        self._clock = clock

    def list_page(self, filters: ModelFilters, page: Page) -> PagedResult[VehicleModel]:
        with self._read() as store:
            return store.models.list_page(filters, page)

    def list_brands(self, page: Page) -> PagedResult[str]:
        with self._read() as store:
            return store.models.list_brands(page)

    def get(self, model_id: str) -> VehicleModel:
        with self._read() as store:
            return _existing(store, model_id)

    def create(self, actor: Principal, **data: Unpack[NewModel]) -> VehicleModel:
        """Puede cualquier cuenta. La marca queda como ya estuviera escrita (VEH-R006)."""
        model = VehicleModel.create(self._clock(), **data)
        with self._write() as store:
            model = _with_known_brand(store, model)
            _ensure_not_repeated(store, model)
            store.models.add(model)
            store.audit.record(self._entry("vehicle_model.created", model.id, actor))
        return model

    def change(self, actor: Principal, model_id: str, changes: ModelChanges) -> VehicleModel:
        actor.require_role(Role.ADMIN)
        with self._write() as store:
            before = _existing(store, model_id)
            after = before.changed(changes, self._clock())
            is_same_brand = after.brand_key == before.brand_key
            if not is_same_brand:
                after = _with_known_brand(store, after)
            if after == before:
                return after
            _ensure_not_repeated(store, after)
            store.models.update(after)
            if is_same_brand and after.brand != before.brand:
                # Corregir como se escribe vale para todos los modelos de la marca.
                store.models.rename_brand(after.brand)
            store.audit.record(self._entry("vehicle_model.updated", model_id, actor))
        return after

    def delete(self, actor: Principal, model_id: str, replacement_id: str | None) -> None:
        """No dice si habia coches o documentos que pasar: son de otros talleres (WKS-R005)."""
        actor.require_role(Role.ADMIN)
        with self._write() as store:
            _existing(store, model_id)
            if replacement_id is not None:
                _ensure_can_replace(store, model_id, replacement_id)
                store.replacement.replace_model(model_id, replacement_id)
                store.documents.replace_model(model_id, replacement_id)
            store.models.delete(model_id)
            store.audit.record(self._entry("vehicle_model.deleted", model_id, actor))

    def _entry(self, action: str, model_id: str, actor: Principal) -> AuditEntry:
        """Sin taller: el cambio afecta a toda la instalacion."""
        return AuditEntry(action, model_id, actor.account_id, None, self._clock())


def _existing(store: VehiclesStore, model_id: str) -> VehicleModel:
    model = store.models.get(model_id)
    if model is None:
        raise ModelNotFoundError
    return model


def _with_known_brand(store: VehiclesStore, model: VehicleModel) -> VehicleModel:
    return replace(model, brand=store.models.find_brand(model.brand) or model.brand)


def _ensure_not_repeated(store: VehiclesStore, model: VehicleModel) -> None:
    same = store.models.find_same(model)
    if same is not None and same.id != model.id:
        raise ModelAlreadyExistsError(same.id)


def _ensure_can_replace(store: VehiclesStore, model_id: str, replacement_id: str) -> None:
    if replacement_id == model_id:
        raise ValidationError(
            "Elige un modelo distinto del que vas a borrar", {"fields": ["replacement_id"]}
        )
    if store.models.get(replacement_id) is None:
        raise ChosenModelNotFoundError("replacement_id")
