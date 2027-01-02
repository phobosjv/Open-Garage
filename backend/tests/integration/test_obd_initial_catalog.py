"""El catalogo de codigos de averia de partida, tal como lo deja la migracion (ADR-0030, ADR-0032).

Con el de verdad: `catalog_database` es la base de datos migrada entera.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from obd_support import found

from app.config import Settings
from app.container import Container
from app.contexts.obd.domain.values import Language
from app.platform.migrations import ALEMBIC_DIR
from obd_catalog.memory import load

OBDEX, MANUFACTURER_LIST, OBDB = 9_533, 6_694, 169


@pytest.fixture(scope="module")
def rows(catalog_database: Path) -> list[sqlite3.Row]:
    with closing(sqlite3.connect(catalog_database)) as db:
        db.row_factory = sqlite3.Row
        return db.execute("SELECT * FROM trouble_code ORDER BY code, brand_key").fetchall()


@pytest.fixture
def catalog(settings: Settings, catalog_database: Path) -> Iterator[Container]:
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(catalog_database, settings.database_path)
    container = Container(settings)
    yield container
    container.engine.dispose()


def _of(rows: list[sqlite3.Row], origin: str) -> list[sqlite3.Row]:
    return [row for row in rows if row["origin"] == origin]


def test_the_generic_codes_come_from_obdex_translated_with_their_originals(
    rows: list[sqlite3.Row],
) -> None:
    """AC-401: titulo, causas y sintomas en español y en ingles; sin coste ni horas."""
    generic = _of(rows, "obdex")

    assert len(generic) == OBDEX
    assert all(row["brand"] is None and row["brand_key"] == "" for row in generic)
    assert all(row["title"] and row["title_en"] for row in generic)
    assert all("title" in json.loads(row["translated"]) for row in generic)
    causes = [cause for row in generic for cause in json.loads(row["causes"])]
    symptoms = [symptom for row in generic for symptom in json.loads(row["symptoms"])]
    assert causes and all(set(cause) == {"text", "text_en", "likelihood"} for cause in causes)
    assert symptoms and all(set(symptom) == {"text", "text_en"} for symptom in symptoms)
    columns = rows[0].keys()  # un sqlite3.Row da sus valores al recorrerlo, no sus columnas
    assert not [name for name in columns if "cost" in name or "hour" in name]


def test_the_brand_codes_of_the_list_carry_their_brand_and_title(
    rows: list[sqlite3.Row],
) -> None:
    """AC-402."""
    brand_codes = _of(rows, "manufacturer_list")

    assert len(brand_codes) == MANUFACTURER_LIST
    assert all(row["brand"] and row["title"] and row["title_en"] for row in brand_codes)
    assert all(row["description"] is None for row in brand_codes)
    assert all(row["causes"] == "[]" and row["symptoms"] == "[]" for row in brand_codes)
    assert all(row["translated"] == '["title"]' for row in brand_codes)


def test_obdb_only_adds_what_the_list_lacks(rows: list[sqlite3.Row]) -> None:
    """AC-406."""
    obdb = _of(rows, "obdb")
    listed = {(row["code"], row["brand_key"]) for row in _of(rows, "manufacturer_list")}

    assert len(obdb) == OBDB
    assert {row["brand"] for row in obdb} == {"Volkswagen", "Hyundai", "Peugeot", "Nissan"}
    assert not {(row["code"], row["brand_key"]) for row in obdb} & listed


def test_every_text_is_the_checked_translation_of_its_original(rows: list[sqlite3.Row]) -> None:
    """AC-403: la de translations.jsonl, que pasa todas las comprobaciones."""
    spanish = {en: each.es for en, each in load().items()}
    pairs = [(row["title_en"], row["title"]) for row in rows]
    for row in rows:
        items = json.loads(row["causes"]) + json.loads(row["symptoms"])
        pairs += [(item["text_en"], item["text"]) for item in items]

    wrong = [en for en, es in pairs if spanish[en] != es]

    assert wrong == []
    assert len(pairs) > len(rows)


def test_descriptions_stay_in_english_until_their_batch(
    rows: list[sqlite3.Row], catalog: Container
) -> None:
    """AC-005 y OBD-R003."""
    described = [row for row in rows if row["description_en"] is not None]

    assert described
    assert all(row["description"] == row["description_en"] for row in described)
    assert not [row for row in described if "description" in json.loads(row["translated"])]
    with catalog.obd_reading() as store:
        p0300 = store.codes.get(_id_of("P0300", ""))
    assert p0300 is not None
    assert p0300.description_language is Language.ENGLISH
    assert p0300.is_machine_translation
    assert found(catalog.obd_reading, "p0300")[0] == ("P0300", None)


def _id_of(code: str, brand_key: str) -> str:
    """El mismo en todas las instalaciones, como los modelos de partida."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"taller-docs/trouble-code/{code}|{brand_key}"))


def test_each_code_has_the_same_id_everywhere(rows: list[sqlite3.Row]) -> None:
    assert all(row["id"] == _id_of(row["code"], row["brand_key"]) for row in rows)


def test_the_migration_can_be_undone(settings: Settings, catalog_database: Path) -> None:
    """Se van las dos tablas, tambien las notas."""
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(catalog_database, settings.database_path)
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    config.set_main_option("sqlalchemy.url", settings.database_url)

    command.downgrade(config, "0015")

    with closing(sqlite3.connect(settings.database_path)) as db:
        tables = {name for (name,) in db.execute("SELECT name FROM sqlite_master")}
        version = db.execute("SELECT version_num FROM alembic_version").fetchone()
    assert not {"trouble_code", "trouble_code_note"} & tables
    assert version == ("0015",)
