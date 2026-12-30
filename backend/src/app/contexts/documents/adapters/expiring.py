"""Que documentos avisan de que caducan (DOC-R018, DOC-R019).

Los coches activos los sabe `vehicles`: aqui llegan solo sus identificadores (ARCH-R002).
"""

from __future__ import annotations

from collections.abc import Collection
from datetime import date

import sqlalchemy as sa
from sqlalchemy.orm import InstrumentedAttribute, aliased

from app.contexts.documents.adapters.tables import DocumentRow, DocumentVehicleRow


def expiring(
    workshop_id: str, until: date, active_cars: Collection[str], vehicle_id: str | None
) -> sa.Select[DocumentRow]:
    """Solo los del taller: los que comparte otro no avisan aqui, aunque los vincule."""
    query = sa.select(DocumentRow).where(
        DocumentRow.workshop_id == workshop_id,
        DocumentRow.is_trashed.is_(False),
        DocumentRow.expires_on <= until,
        _uncovered(workshop_id, active_cars),
    )
    if vehicle_id is not None:
        query = query.where(_linked_to(workshop_id, vehicle_id, active_cars))
    # El identificador deshace los empates: un documento no puede salir en dos paginas.
    return query.order_by(DocumentRow.expires_on, DocumentRow.created_at, DocumentRow.id)


def covered(workshop_id: str, document_id: str, active_cars: Collection[str]) -> sa.Select[bool]:
    return sa.select(sa.not_(_uncovered(workshop_id, active_cars))).where(
        DocumentRow.id == document_id
    )


def _uncovered(workshop_id: str, active_cars: Collection[str]) -> sa.ColumnElement[bool]:
    """Sin coches del taller, o con alguno activo que no tenga otro que caduque mas tarde.

    Los coches que el taller pone en un documento compartido por otro no cuentan para el otro.
    """
    any_car = aliased(DocumentVehicleRow)
    has_cars = sa.exists().where(
        any_car.document_id == DocumentRow.id, any_car.workshop_id == workshop_id
    )
    car = aliased(DocumentVehicleRow)
    car_still_waiting = sa.exists().where(
        car.document_id == DocumentRow.id,
        car.workshop_id == workshop_id,
        car.vehicle_id.in_(list(active_cars)),
        sa.not_(_renewed(workshop_id, car.vehicle_id)),
    )
    return sa.or_(sa.not_(has_cars), car_still_waiting)


def _renewed(workshop_id: str, vehicle_id: InstrumentedAttribute[str]) -> sa.Exists:
    """Ese coche tiene otro documento del taller, de la misma categoria, que caduca mas tarde.

    La misma, no una subcategoria suya. Lo de la papelera no tapa nada.
    """
    newer = aliased(DocumentRow)
    link = aliased(DocumentVehicleRow)
    # Dos niveles por debajo, SQLAlchemy no enlaza solo lo de fuera: copiaria las tablas.
    return (
        sa.exists()
        .where(
            link.vehicle_id == vehicle_id,
            newer.id == link.document_id,
            newer.workshop_id == workshop_id,
            newer.is_trashed.is_(False),
            newer.category_id == DocumentRow.category_id,
            newer.expires_on > DocumentRow.expires_on,
        )
        .correlate_except(newer, link)
    )


def _linked_to(
    workshop_id: str, vehicle_id: str, active_cars: Collection[str]
) -> sa.ColumnElement[bool]:
    """De un coche archivado, de otro taller o que no existe, nada."""
    if vehicle_id not in active_cars:
        return sa.false()
    link = aliased(DocumentVehicleRow)
    return sa.exists().where(
        link.document_id == DocumentRow.id,
        link.workshop_id == workshop_id,
        link.vehicle_id == vehicle_id,
    )
