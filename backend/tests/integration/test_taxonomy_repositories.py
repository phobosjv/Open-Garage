"""Repositorio de `taxonomy` con SQLite real (TEST-R004). Parte del arbol de la migracion."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from app.container import Container
from app.contexts.taxonomy.domain.category import Category
from app.contexts.taxonomy.ports.repositories import TaxonomyTransaction
from app.shared.audit import AuditEntry
from app.shared.errors import ConflictError, NotFoundError
from app.shared.ids import new_id
from app.shared.pagination import Page

NOW = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
SAME_NAMES = ["distribucion", "DISTRIBUCIÓN", "Distribución."]

Saved = Callable[[], dict[str, list[sa.Row]]]
Paths = Callable[[], dict[str, str]]


@pytest.fixture
def taxonomy(container: Container) -> TaxonomyTransaction:
    return container.taxonomy_transaction


@pytest.fixture
def initial(taxonomy: TaxonomyTransaction) -> dict[str, Category]:
    """Las de partida, por su nombre: no se repite ninguno."""
    with taxonomy() as store:
        return {category.name: category for category in store.categories.list_all()}


@pytest.fixture
def paths(saved: Saved) -> Paths:
    """La ruta guardada de cada categoria, por su nombre."""
    return lambda: {row.name: row.path for row in saved()["category"]}


def _category(name: str, parent: Category | None = None) -> Category:
    return Category(id=new_id(), name=name, parent_id=parent.id if parent else None)


def _add(taxonomy: TaxonomyTransaction, *categories: Category) -> None:
    with taxonomy() as store:
        for category in categories:
            store.categories.add(category)


def _update(taxonomy: TaxonomyTransaction, category: Category) -> None:
    with taxonomy() as store:
        store.categories.update(category)


def _delete(taxonomy: TaxonomyTransaction, category: Category) -> None:
    with taxonomy() as store:
        store.categories.delete(category.id)


# --- Consultar


def test_category_is_read_as_it_was_saved(
    taxonomy: TaxonomyTransaction, initial: dict[str, Category], paths: Paths
) -> None:
    tools = replace(_category("Herramientas"), is_system=True)
    belts = _category("Correas y cadenas", initial["Distribución"])

    _add(taxonomy, tools, belts)

    with taxonomy() as store:
        saved = store.categories.list_all()
    assert len(saved) == len(initial) + 2
    assert tools in saved
    assert belts in saved
    assert paths()["Herramientas"] == "herramientas"
    assert paths()["Correas y cadenas"] == "motor/distribucion/correas-y-cadenas"


def test_tree_is_listed_in_pages(taxonomy: TaxonomyTransaction) -> None:
    """AC-109."""
    with taxonomy() as store:
        whole = store.categories.list_page(Page(limit=100))
        pages = [store.categories.list_page(Page(20, offset)) for offset in (0, 20, 40, 60)]

    assert [len(page.items) for page in pages] == [20, 20, 12, 0]
    assert [each for page in pages for each in page.items] == whole.items
    assert {page.total for page in (whole, *pages)} == {52}


def test_main_categories_that_start_the_same_do_not_mix(taxonomy: TaxonomyTransaction) -> None:
    """AC-108."""
    electric = _category("Motor eléctrico")
    _add(taxonomy, electric, _category("Baterías", electric))

    with taxonomy() as store:
        names = [each.name for each in store.categories.list_page(Page(limit=100)).items]

    first = names.index("Motor")
    assert names[first + 1 : first + 11] == [
        "Alimentación e inyección",
        "Bloque y culata",
        "Distribución",
        "Escape y emisiones",
        "Lubricación",
        "Refrigeración",
        "Turbo y admisión",
        "Motor eléctrico",
        "Baterías",
        "Sistema eléctrico y electrónica",
    ]


def test_reading_does_not_wait_for_whoever_is_writing(
    container: Container, taxonomy: TaxonomyTransaction, initial: dict[str, Category]
) -> None:
    with taxonomy() as store:
        store.categories.delete(initial["Distribución"].id)
        with container.taxonomy_reading() as reading:
            assert initial["Distribución"] in reading.categories.list_all()


# --- Nombres repetidos


@pytest.mark.parametrize("name", SAME_NAMES)
def test_repeated_name_in_the_same_place_is_a_conflict(
    taxonomy: TaxonomyTransaction, initial: dict[str, Category], saved: Saved, name: str
) -> None:
    """AC-101, aunque el dominio no lo hubiera visto."""
    before = saved()

    with pytest.raises(ConflictError) as added:
        _add(taxonomy, _category(name, initial["Motor"]))
    with pytest.raises(ConflictError) as renamed:
        _update(taxonomy, replace(initial["Lubricación"], name=name))

    assert added.value.details == renamed.value.details == {"fields": ["name"]}
    assert saved() == before


def test_same_name_is_valid_in_another_branch(
    taxonomy: TaxonomyTransaction, initial: dict[str, Category]
) -> None:
    """AC-102."""
    _add(taxonomy, _category("Distribución", initial["Frenos"]), _category("Distribución"))

    with taxonomy() as store:
        names = [each.name for each in store.categories.list_all()]
    assert names.count("Distribución") == 3


def test_category_does_not_clash_with_itself(
    taxonomy: TaxonomyTransaction, initial: dict[str, Category], paths: Paths
) -> None:
    """AC-101."""
    _update(taxonomy, replace(initial["Distribución"], name="DISTRIBUCIÓN"))

    assert paths()["DISTRIBUCIÓN"] == "motor/distribucion"


def test_other_integrity_errors_are_not_announced_as_a_taken_name(
    taxonomy: TaxonomyTransaction, initial: dict[str, Category]
) -> None:
    with pytest.raises(IntegrityError, match=r"category\.id"):
        _add(taxonomy, replace(initial["Motor"], name="Otra"))


# --- Renombrar, mover y borrar


def test_renaming_changes_the_path_of_everything_below(
    taxonomy: TaxonomyTransaction, initial: dict[str, Category], paths: Paths
) -> None:
    """AC-004. Las dos principales nuevas se parecen a «Motor», pero no cuelgan de ella."""
    electric, starter = _category("Motor eléctrico"), _category("Arranque motor")
    _add(taxonomy, electric, _category("Baterías", electric))
    _add(taxonomy, starter, _category("Escobillas", starter))
    _add(taxonomy, _category("Correas", initial["Distribución"]))
    before = paths()

    _update(taxonomy, replace(initial["Motor"], name="Motor térmico"))

    after = paths()
    assert before.pop("Motor") == "motor"
    assert after.pop("Motor térmico") == "motor-termico"
    assert after["Correas"] == "motor-termico/distribucion/correas"
    assert after == {
        name: path.replace("motor/", "motor-termico/") if path.startswith("motor/") else path
        for name, path in before.items()
    }


def test_moving_takes_along_everything_below(
    taxonomy: TaxonomyTransaction, initial: dict[str, Category], paths: Paths
) -> None:
    """AC-005."""
    belts = _category("Correas", initial["Distribución"])
    _add(taxonomy, belts)
    before = paths()
    moved = replace(initial["Distribución"], parent_id=initial["Mantenimiento y revisiones"].id)

    _update(taxonomy, moved)

    assert paths() == {
        **before,
        "Distribución": "mantenimiento-y-revisiones/distribucion",
        "Correas": "mantenimiento-y-revisiones/distribucion/correas",
    }
    with taxonomy() as store:
        saved = store.categories.list_all()
    assert moved in saved
    assert belts in saved


def test_subcategory_becomes_a_main_one(
    taxonomy: TaxonomyTransaction, initial: dict[str, Category], paths: Paths
) -> None:
    """AC-110."""
    _add(taxonomy, _category("Bujías", initial["Encendido"]))

    _update(taxonomy, replace(initial["Encendido"], parent_id=None))

    assert paths()["Encendido"] == "encendido"
    assert paths()["Bujías"] == "encendido/bujias"


def test_name_is_free_again_after_moving_or_deleting(
    taxonomy: TaxonomyTransaction, initial: dict[str, Category]
) -> None:
    """AC-006."""
    _update(taxonomy, replace(initial["Distribución"], parent_id=initial["Frenos"].id))
    _delete(taxonomy, initial["Lubricación"])

    again = [_category(name, initial["Motor"]) for name in ("Distribución", "Lubricación")]
    _add(taxonomy, *again)

    with taxonomy() as store:
        saved = store.categories.list_all()
    assert set(again) < set(saved)
    assert initial["Lubricación"] not in saved


def test_category_in_use_is_not_deleted(
    taxonomy: TaxonomyTransaction, initial: dict[str, Category], saved: Saved
) -> None:
    """AC-203, aunque el dominio no lo hubiera visto."""
    _add(taxonomy, _category("Correas", initial["Distribución"]))
    before = saved()

    with pytest.raises(ConflictError):
        _delete(taxonomy, initial["Distribución"])

    assert saved() == before


@pytest.mark.parametrize("change", [_update, _delete])
def test_unknown_category_is_not_found(
    taxonomy: TaxonomyTransaction,
    saved: Saved,
    change: Callable[[TaxonomyTransaction, Category], None],
) -> None:
    before = saved()

    with pytest.raises(NotFoundError, match="No se encontró la categoría"):
        change(taxonomy, _category("Fantasma"))

    assert saved() == before


def test_change_and_its_record_go_together(
    taxonomy: TaxonomyTransaction, initial: dict[str, Category], saved: Saved
) -> None:
    """DATA-R009."""
    before = saved()
    category_id = initial["Distribución"].id
    entry = AuditEntry("category.deleted", category_id, "ana", None, NOW)

    with pytest.raises(RuntimeError), taxonomy() as store:
        store.categories.delete(category_id)
        store.audit.record(entry)
        raise RuntimeError("fallo simulado")
    assert saved() == before

    with taxonomy() as store:
        store.categories.delete(category_id)
        store.audit.record(entry)
    assert len(saved()["category"]) == len(before["category"]) - 1
    assert [row.action for row in saved()["audit_log"]] == ["category.deleted"]
