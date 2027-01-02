"""Codigos de averia OBD2: el catalogo comun y las notas de cada taller (E10, ADR-0030).

El catalogo de partida esta en el fichero .jsonl del mismo nombre, que escribe
`tools/obd_catalog export` con las traducciones de `translations.jsonl`. Sale de:

- OBDex, commit 143c98abd01df1710f9b55767ae9f1c4079f0a4b (CC0): 9.533 genericos.
- Wal33D/dtc-database, commit a39716faaa75d0089bf5e9acb505ed2898277997 (MIT): 6.694 de marca.
- OBDb (CC-BY-SA-4.0): 169 de marca que la lista anterior no trae, de estos commits:
  - Volkswagen 9370100809b3919cc1203cd75e4f7d60cbf12013
  - Hyundai 3e763addf02bd03452d0379db188b66db475161e
  - Peugeot fbd2caa3aa55164473b23070c86b4ba197befea5
  - Nissan f34591a7247456123596ed0c16e302d723f6936b

Las descripciones quedan en ingles: su traduccion llega por tandas, cada una con su migracion,
que solo cambia los textos que el `admin` no ha corregido (OBD-R005).

Revision ID: 0016
Revises: 0015
Create Date: 2027-01-02 20:00:00+00:00
"""

from __future__ import annotations

import json
import re
import unicodedata
import uuid
from collections.abc import Iterator, Sequence
from itertools import batched
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

INITIAL_CATALOG = Path(__file__).with_suffix(".jsonl")
CATALOG_VERSION = "1"
# De tantos en tantos: el servidor tiene poca memoria, y el fichero ocupa unos 20 MB.
CHUNK = 500
_SYSTEMS = {"P": "powertrain", "C": "chassis", "B": "body", "U": "network"}
_WORD = re.compile(r"[^\W_]+")


def upgrade() -> None:
    trouble_code = _create_tables()
    with INITIAL_CATALOG.open(encoding="utf-8") as file:
        for chunk in batched(_rows(file), CHUNK):
            op.bulk_insert(trouble_code, list(chunk))


def _create_tables() -> sa.Table:
    trouble_code = op.create_table(
        "trouble_code",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("brand", sa.Text(), nullable=True),
        sa.Column("brand_key", sa.Text(), nullable=False),
        sa.Column("system", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("title_en", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("description_en", sa.Text(), nullable=True),
        sa.Column("causes", sa.Text(), nullable=False),
        sa.Column("symptoms", sa.Text(), nullable=False),
        sa.Column("search_key", sa.Text(), nullable=False),
        sa.Column("origin", sa.Text(), nullable=False),
        sa.Column("translated", sa.Text(), nullable=False),
        sa.Column("edited", sa.Text(), nullable=False),
        sa.Column("edited_at", sa.DateTime(), nullable=True),
        sa.Column("catalog_version", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "system IN ('powertrain', 'chassis', 'body', 'network')",
            name=op.f("ck_trouble_code_system"),
        ),
        sa.CheckConstraint(
            "origin IN ('obdex', 'manufacturer_list', 'obdb', 'admin')",
            name=op.f("ck_trouble_code_origin"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trouble_code")),
        sa.UniqueConstraint("code", "brand_key", name=op.f("uq_trouble_code_code")),
    )
    op.create_table(
        "trouble_code_note",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("workshop_id", sa.Text(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("brand_key", sa.Text(), nullable=False),
        sa.Column("author_id", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(
            ["author_id"], ["account.id"], name=op.f("fk_trouble_code_note_author_id_account")
        ),
        sa.ForeignKeyConstraint(
            ["workshop_id"], ["workshop.id"], name=op.f("fk_trouble_code_note_workshop_id_workshop")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trouble_code_note")),
    )
    op.create_index(
        op.f("ix_trouble_code_note_workshop_id"),
        "trouble_code_note",
        ["workshop_id", "code", "brand_key"],
    )
    return trouble_code


def _rows(lines: Iterator[str]) -> Iterator[dict[str, object]]:
    for line in lines:
        yield _row(json.loads(line))


# Any: es una linea de JSON, con la forma que le da `export` (tools/obd_catalog/catalog.py).
def _row(entry: dict[str, Any]) -> dict[str, object]:
    """Lo que escribe `export`, con lo que solo calcula la aplicacion."""
    code, brand = entry["code"], entry["brand"]
    brand_key = "" if brand is None else _comparable(brand)
    title, title_en = entry["title"], entry["title_en"]
    return {
        # El mismo en todas las instalaciones.
        "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"taller-docs/trouble-code/{code}|{brand_key}")),
        "code": code,
        "brand": brand,
        "brand_key": brand_key,
        "system": _SYSTEMS[code[0]],
        "title": title,
        "title_en": title_en,
        # En ingles hasta que llegue su tanda (OBD-R003).
        "description": entry["description_en"],
        "description_en": entry["description_en"],
        "causes": _json(entry["causes"]),
        "symptoms": _json(entry["symptoms"]),
        "search_key": " ".join(_WORD.findall(_plain(f"{title} {title_en}"))),
        "origin": entry["origin"],
        "translated": _json(sorted(entry["translated"])),
        "edited": "[]",
        "edited_at": None,
        "catalog_version": CATALOG_VERSION,
    }


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)


def _plain(text: str) -> str:
    """Copia de las reglas de la aplicacion: si alli cambian, esta migracion no puede cambiar."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).lower()


def _comparable(text: str) -> str:
    return re.sub(r"[^a-z0-9+]", "", _plain(text))


def downgrade() -> None:
    """Se van el catalogo y las notas de los talleres."""
    op.drop_index(op.f("ix_trouble_code_note_workshop_id"), table_name="trouble_code_note")
    op.drop_table("trouble_code_note")
    op.drop_table("trouble_code")
