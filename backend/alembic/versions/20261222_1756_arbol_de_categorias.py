"""Arbol de categorias, con las de partida (E3).

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-22 17:56:00+00:00
"""

from __future__ import annotations

import re
import unicodedata
import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# El arbol de la spec a dia de hoy. Las principales son las del sistema.
INITIAL_TREE = {
    "Motor": (
        "Bloque y culata",
        "Distribución",
        "Lubricación",
        "Refrigeración",
        "Alimentación e inyección",
        "Turbo y admisión",
        "Escape y emisiones",
    ),
    "Transmisión y embrague": (
        "Embrague",
        "Caja de cambios manual",
        "Caja de cambios automática",
        "Diferencial y palieres",
        "Cadena, correa y cardán",
    ),
    "Frenos": (
        "Discos y pastillas",
        "Tambores y zapatas",
        "Circuito hidráulico",
        "Freno de estacionamiento",
        "ABS y control de estabilidad",
    ),
    "Suspensión y dirección": (
        "Amortiguadores y muelles",
        "Horquilla",
        "Brazos y rótulas",
        "Dirección",
        "Ruedas y neumáticos",
    ),
    "Sistema eléctrico y electrónica": (
        "Esquemas eléctricos",
        "Encendido",
        "Iluminación",
        "Batería, carga y arranque",
        "Centralitas y sensores",
        "Cuadro de instrumentos",
    ),
    "Carrocería y chasis": (
        "Puertas, lunas y cerraduras",
        "Interior y asientos",
        "Pintura y corrosión",
        "Airbag y cinturones",
    ),
    "Climatización": ("Aire acondicionado", "Calefacción y ventilación"),
    "Diagnosis y códigos OBD2": ("Códigos de avería", "Guías de diagnosis"),
    "Mantenimiento y revisiones": (
        "Planes de mantenimiento",
        "Pares de apriete",
        "Aceites, líquidos y capacidades",
    ),
    "Documentación general": ("Manuales de taller", "Manuales de usuario", "Fichas técnicas"),
}


def upgrade() -> None:
    category = op.create_table(
        "category",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("parent_id", sa.Text(), nullable=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("is_system", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["parent_id"], ["category.id"], name=op.f("fk_category_parent_id_category")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_category")),
        sa.UniqueConstraint("path", name=op.f("uq_category_path")),
    )
    op.create_index(op.f("ix_category_parent_id"), "category", ["parent_id"])
    op.bulk_insert(category, _initial_rows())


def _initial_rows() -> list[dict[str, object]]:
    rows = []
    for name, subcategories in INITIAL_TREE.items():
        main = _row(name, _slugify(name), parent_id=None)
        rows.append(main)
        for subcategory in subcategories:
            path = f"{main['path']}/{_slugify(subcategory)}"
            rows.append(_row(subcategory, path, parent_id=main["id"]))
    return rows


def _row(name: str, path: str, parent_id: object) -> dict[str, object]:
    return {
        # El mismo en todas las instalaciones: el codigo puede contar con las del sistema.
        "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"taller-docs/category/{path}")),
        "parent_id": parent_id,
        "name": name,
        "slug": path.rpartition("/")[2],
        "path": path,
        "is_system": parent_id is None,
    }


def _slugify(name: str) -> str:
    """Copia de la regla del dominio: si alli cambia, esta migracion no puede cambiar."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return "-".join(re.findall(r"[a-z0-9]+", plain.lower()))


def downgrade() -> None:
    op.drop_table("category")
