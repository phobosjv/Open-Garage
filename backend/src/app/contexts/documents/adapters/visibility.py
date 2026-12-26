"""Que documentos alcanza cada taller. Es el unico filtro: lo usan la lista y la busqueda.

Un taller ve lo suyo y lo compartido (WKS-R006).
"""

from __future__ import annotations

from collections.abc import Collection, Iterable

import sqlalchemy as sa

from app.contexts.documents.adapters.tables import (
    DocumentBrandRow,
    DocumentModelRow,
    DocumentRow,
    DocumentVehicleRow,
)
from app.contexts.documents.ports.search import DocumentFilters


def is_visible_to(workshop_id: str) -> sa.ColumnElement[bool]:
    return sa.or_(DocumentRow.workshop_id == workshop_id, DocumentRow.is_shared)


def is_linked_to_model(model_ids: Collection[str]) -> sa.ColumnElement[bool]:
    link = DocumentModelRow
    return sa.exists().where(link.document_id == DocumentRow.id, link.model_id.in_(model_ids))


def is_linked_to_brand(brand_keys: Collection[str]) -> sa.ColumnElement[bool]:
    link = DocumentBrandRow
    return sa.exists().where(link.document_id == DocumentRow.id, link.brand_key.in_(brand_keys))


def is_linked_to_vehicle(workshop_id: str, vehicle_ids: Collection[str]) -> sa.ColumnElement[bool]:
    return has_vehicle_of(workshop_id).where(DocumentVehicleRow.vehicle_id.in_(vehicle_ids))


def has_vehicle_of(workshop_id: str) -> sa.Exists:
    """De los coches de otros talleres no se dice nada (WKS-R004)."""
    link = DocumentVehicleRow
    return sa.exists().where(link.document_id == DocumentRow.id, link.workshop_id == workshop_id)


def conditions(workshop_id: str, filters: DocumentFilters) -> Iterable[sa.ColumnElement[bool]]:
    yield is_visible_to(workshop_id)
    yield DocumentRow.is_trashed == filters.is_trashed
    if filters.only_own:
        yield DocumentRow.workshop_id == workshop_id
    if filters.only_shared:
        yield DocumentRow.is_shared.is_(True)
    if filters.category_ids is not None:
        yield DocumentRow.category_id.in_(filters.category_ids)
    if filters.kind is not None:
        yield DocumentRow.kind == filters.kind
    if filters.model_id is not None:
        yield is_linked_to_model([filters.model_id])
    if filters.model_ids is not None:
        yield is_linked_to_model(filters.model_ids)
    if filters.vehicle_id is not None:
        yield is_linked_to_vehicle(workshop_id, [filters.vehicle_id])
