"""Lo que otros contextos piden sobre los documentos (ARCH-R002).

Cada clase cumple un puerto de quien la usa, dentro de su misma transaccion. Las une
`container.py`.
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.orm import Session as DbSession

from app.contexts.documents.adapters.tables import (
    DocumentBrandRow,
    DocumentModelRow,
    DocumentRow,
    DocumentVehicleRow,
)


class SqlCategoryDocuments:
    """Cumple el puerto `CategoryDocuments` de `taxonomy`."""

    def __init__(self, db: DbSession) -> None:
        self._db = db

    def move(self, category_id: str, replacement_id: str) -> None:
        """Los de todos los talleres, sin decir si habia alguno (WKS-R005)."""
        query = sa.update(DocumentRow).where(DocumentRow.category_id == category_id)
        self._db.execute(query.values(category_id=replacement_id))


class SqlVehicleDocuments:
    """Cumple el puerto `VehicleDocuments` de `vehicles`."""

    def __init__(self, db: DbSession) -> None:
        self._db = db

    def replace_model(self, model_id: str, replacement_id: str) -> None:
        """Los de todos los talleres, sin decir si habia alguno (WKS-R005)."""
        query = sa.update(DocumentModelRow).where(DocumentModelRow.model_id == model_id)
        # Un documento puede estar ya en los dos modelos: se queda con un solo vinculo.
        self._db.execute(query.prefix_with("OR REPLACE").values(model_id=replacement_id))

    def release_unit(self, workshop_id: str, unit_id: str) -> None:
        link = DocumentVehicleRow
        of_unit = sa.and_(link.workshop_id == workshop_id, link.vehicle_id == unit_id)
        only_of_unit = sa.and_(
            DocumentRow.workshop_id == workshop_id,
            DocumentRow.is_shared.is_(False),
            DocumentRow.id.in_(sa.select(link.document_id).where(of_unit)),
            DocumentRow.is_general.is_(False),
            ~_has_another_car(workshop_id, unit_id),
            ~sa.exists().where(DocumentBrandRow.document_id == DocumentRow.id),
            ~sa.exists().where(DocumentModelRow.document_id == DocumentRow.id),
        )
        self._db.execute(sa.update(DocumentRow).where(only_of_unit).values(is_trashed=True))
        self._db.execute(sa.delete(link).where(of_unit))


def _has_another_car(workshop_id: str, unit_id: str) -> sa.ColumnElement[bool]:
    """Los de otros talleres no cuentan: se notaria que alguno lo usaba (WKS-R004)."""
    link = DocumentVehicleRow
    return sa.exists().where(
        link.document_id == DocumentRow.id,
        link.workshop_id == workshop_id,
        link.vehicle_id != unit_id,
    )
