"""El arbol de partida, tal como lo deja la migracion (AC-001)."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from contextlib import closing

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from app.config import Settings
from app.container import Container
from app.contexts.taxonomy.domain.category import Category, CategoryTree
from app.platform.migrations import ALEMBIC_DIR, migrate
from app.shared.pagination import Page

INITIAL_TREE = """
Carrocería y chasis
    Airbag y cinturones
    Interior y asientos
    Pintura y corrosión
    Puertas, lunas y cerraduras
Climatización
    Aire acondicionado
    Calefacción y ventilación
Diagnosis y códigos OBD2
    Códigos de avería
    Guías de diagnosis
Documentación general
    Fichas técnicas
    Manuales de taller
    Manuales de usuario
Frenos
    ABS y control de estabilidad
    Circuito hidráulico
    Discos y pastillas
    Freno de estacionamiento
    Tambores y zapatas
Mantenimiento y revisiones
    Aceites, líquidos y capacidades
    Pares de apriete
    Planes de mantenimiento
Motor
    Alimentación e inyección
    Bloque y culata
    Distribución
    Escape y emisiones
    Lubricación
    Refrigeración
    Turbo y admisión
Sistema eléctrico y electrónica
    Batería, carga y arranque
    Centralitas y sensores
    Cuadro de instrumentos
    Encendido
    Esquemas eléctricos
    Iluminación
Suspensión y dirección
    Amortiguadores y muelles
    Brazos y rótulas
    Dirección
    Horquilla
    Ruedas y neumáticos
Transmisión y embrague
    Cadena, correa y cardán
    Caja de cambios automática
    Caja de cambios manual
    Diferencial y palieres
    Embrague
"""

SYSTEM_IDS = {
    "Carrocería y chasis": "63615398-e4b4-5e2a-ae49-84f56ba621e5",
    "Climatización": "41f165e5-c166-53e3-b1ad-ec54e8d61df5",
    "Diagnosis y códigos OBD2": "92097d89-3504-5478-bcab-7df6f06a8b6b",
    "Documentación general": "8b2f6028-d35d-5f90-adbb-187cb41b6b51",
    "Frenos": "18222ecd-5d96-5b6d-b93c-4fbc1ca24aa7",
    "Mantenimiento y revisiones": "fea00fa9-d821-5c96-a0c0-9d415f8dec51",
    "Motor": "c90b094f-c5c2-515d-97ff-f699d25a28b4",
    "Sistema eléctrico y electrónica": "2489d2ac-286f-535f-8ebf-53993755017c",
    "Suspensión y dirección": "a6312e42-0e7d-504c-a1fd-587cd26f3ed5",
    "Transmisión y embrague": "d192b187-b587-5877-aa94-a4c63a874710",
}


@pytest.fixture
def alembic_config(settings: Settings) -> Config:
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    config.set_main_option("sqlalchemy.url", settings.database_url)
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    return config


def _categories(container: Container) -> list[Category]:
    with container.taxonomy_reading() as store:
        return list(store.categories.list_page(Page(limit=100)).items)


def _drawn(categories: list[Category]) -> str:
    """Cada una con el margen de su nivel. Falla si sale antes que la que la contiene."""
    margin = {None: ""}
    text = "\n"
    for category in categories:
        margin[category.id] = f"{margin[category.parent_id]}    "
        text += f"{margin[category.parent_id]}{category.name}\n"
    return text


def test_new_installation_starts_with_the_tree_of_the_spec(container: Container) -> None:
    assert _drawn(_categories(container)) == INITIAL_TREE


def test_previous_installation_gets_the_tree_and_keeps_its_data(
    settings: Settings, alembic_config: Config
) -> None:
    command.upgrade(alembic_config, "0002")
    workshop = ("norte", "Taller Norte", 1, "2026-12-22 10:00:00.000000")
    with closing(sqlite3.connect(settings.database_path)) as db:
        db.execute("INSERT INTO workshop VALUES (?, ?, ?, ?)", workshop)
        db.commit()

    migrate(settings)

    container = Container(settings)
    assert _drawn(_categories(container)) == INITIAL_TREE
    container.engine.dispose()
    with closing(sqlite3.connect(settings.database_path)) as db:
        assert db.execute("SELECT * FROM workshop").fetchall() == [workshop]


def test_only_the_main_ones_are_of_the_system_with_the_same_id_everywhere(
    container: Container,
) -> None:
    """Cambiar uno de estos identificadores romperia las instalaciones que ya existen."""
    categories = _categories(container)

    assert {each.name: each.id for each in categories if each.is_system} == SYSTEM_IDS
    assert all(each.is_system == (each.parent_id is None) for each in categories)


def test_initial_tree_follows_the_rules_of_the_domain(container: Container) -> None:
    categories = _categories(container)
    tree = CategoryTree(categories)

    assert [tree.change(each.id, each.name, None) for each in categories] == categories


def test_initial_tree_is_stored_like_any_other_category(
    container: Container, saved: Callable[[], dict[str, list[sa.Row]]]
) -> None:
    """La migracion calcula las rutas por su cuenta, y tienen que salir las mismas."""
    before = saved()

    with container.taxonomy_transaction() as store:
        for category in store.categories.list_all():
            store.categories.update(category)

    assert saved() == before


def test_migration_can_be_undone(settings: Settings, alembic_config: Config) -> None:
    command.upgrade(alembic_config, "0003")
    command.downgrade(alembic_config, "0002")

    with closing(sqlite3.connect(settings.database_path)) as db:
        tables = {name for (name,) in db.execute("SELECT name FROM sqlite_master")}
    assert "workshop" in tables
    assert not {name for name in tables if "category" in name}
