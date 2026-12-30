"""Las dos fechas de un documento: la suya y cuando caduca o toca la siguiente (DOC-R017).

Los documentos que ya había se quedan sin ninguna.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-30 12:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Sin reconstruir la tabla: perdería los disparadores del índice de búsqueda (ADR-0020). Por eso la
# comprobación va en la propia columna, que SQLite sí admite al añadirla.
_EXPIRES_ON = (
    "ALTER TABLE document ADD COLUMN expires_on DATE "
    "CONSTRAINT ck_document_dates CHECK (expires_on >= issued_on)"
)
_INDEX = "ix_document_workshop_id_expires_on"


def upgrade() -> None:
    op.add_column("document", sa.Column("issued_on", sa.Date(), nullable=True))
    op.execute(_EXPIRES_ON)
    op.create_index(_INDEX, "document", ["workshop_id", "expires_on"])


def downgrade() -> None:
    op.drop_index(_INDEX, "document")
    # Primero la que lleva la comprobación: SQLite no quita una columna que otra nombra.
    op.drop_column("document", "expires_on")
    op.drop_column("document", "issued_on")
