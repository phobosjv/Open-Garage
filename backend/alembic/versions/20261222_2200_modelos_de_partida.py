"""Marcas y modelos habituales, para no empezar de cero (E4).

La lista esta en el CSV del mismo nombre. `source` es el articulo de Wikipedia, con su
version, del que salen los anos. Las fuentes se explican en `docs/governance/data_governance.md`.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-22 22:00:00+00:00
"""

from __future__ import annotations

import csv
import re
import unicodedata
import uuid
from collections.abc import Sequence
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

INITIAL_MODELS = Path(__file__).with_suffix(".csv")
NUMBERS = ("year_from", "year_to", "displacement_cc", "power_cv")
TEXTS = ("kind", "brand", "name", "fuel")
KEYS = ("brand_key", "name_key", "identity_key")

vehicle_model = sa.table(
    "vehicle_model",
    sa.column("id", sa.Text),
    *(sa.column(name, sa.Text) for name in (*TEXTS, *KEYS)),
    *(sa.column(name, sa.Integer) for name in NUMBERS),
)
vehicle_unit = sa.table("vehicle_unit", sa.column("model_id", sa.Text))


def upgrade() -> None:
    """Lo que ya hay se queda como esta, tambien la forma de escribir cada marca."""
    table = vehicle_model.c
    saved = op.get_bind().execute(sa.select(table.identity_key, table.brand_key, table.brand)).all()
    existing = {row.identity_key for row in saved}
    brands = {row.brand_key: row.brand for row in saved}
    rows = [
        {**row, "brand": brands.get(str(row["brand_key"]), row["brand"])}
        for row in _initial_rows()
        if row["identity_key"] not in existing
    ]
    op.bulk_insert(vehicle_model, rows)


def _initial_rows() -> list[dict[str, object]]:
    with INITIAL_MODELS.open(encoding="utf-8", newline="") as file:
        return [_row(line) for line in csv.DictReader(file)]


def _row(line: dict[str, str]) -> dict[str, object]:
    numbers = {name: int(line[name]) if line[name] else None for name in NUMBERS}
    brand_key, name_key = _comparable(line["brand"]), _comparable(line["name"])
    identity = (
        brand_key,
        name_key,
        numbers["year_from"],
        numbers["year_to"],
        line["fuel"],
        numbers["displacement_cc"],
        numbers["power_cv"],
        None,  # el codigo de motor: la lista no lo trae
    )
    identity_key = "|".join("" if part is None else str(part) for part in identity)
    return {
        # El mismo en todas las instalaciones.
        "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"taller-docs/vehicle-model/{identity_key}")),
        **{name: line[name] for name in TEXTS},
        **numbers,
        "brand_key": brand_key,
        "name_key": name_key,
        "identity_key": identity_key,
    }


def _comparable(text: str) -> str:
    """Copia de la regla del dominio: si alli cambia, esta migracion no puede cambiar."""
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9+]", "", plain.lower())


def downgrade() -> None:
    """Quita los de la lista, salvo los que ya usa algun coche."""
    in_use = sa.select(vehicle_unit.c.model_id)
    delete = sa.delete(vehicle_model).where(
        vehicle_model.c.id == sa.bindparam("initial_id"), vehicle_model.c.id.not_in(in_use)
    )
    op.get_bind().execute(delete, [{"initial_id": row["id"]} for row in _initial_rows()])
