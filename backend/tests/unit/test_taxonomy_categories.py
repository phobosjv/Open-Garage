"""Arbol de categorias: nombres, niveles, movimientos y borrado (TAX-R001 a TAX-R007)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from functools import partial

import pytest

from app.contexts.taxonomy.domain.category import Category, CategoryTree, Destination
from app.shared.errors import ConflictError, DomainError, NotFoundError, ValidationError

# El `id` de cada una es su `slug`, para que las pruebas se lean solas.
TREE = CategoryTree(
    [
        Category(id="motor", name="Motor", is_system=True),
        Category(id="distribucion", name="Distribución", parent_id="motor"),
        Category(id="correas", name="Correas", parent_id="distribucion"),
        Category(id="lubricacion", name="Lubricación", parent_id="motor"),
        Category(id="frenos", name="Frenos", is_system=True),
        Category(id="tambores", name="Tambores", parent_id="frenos"),
        Category(id="climatizacion", name="Climatización", is_system=True),
        Category(id="catalogos", name="Catálogos"),
        Category(id="herramientas", name="Herramientas"),
        Category(id="extractores", name="Extractores", parent_id="herramientas"),
        Category(id="llaves", name="Llaves", parent_id="herramientas"),
        Category(id="llaves-fijas", name="Llaves fijas", parent_id="llaves"),
        Category(id="llaves-de-vaso", name="Llaves de vaso", parent_id="llaves"),
    ]
)

Operation = Callable[[], object]

BAD_NAME = "El nombre debe tener entre 1 y 60 caracteres, con alguna letra o número"
NAME_TAKEN = "Ya hay una categoría con ese nombre en ese lugar"
SYSTEM_IS_FIXED = "Las categorías del sistema se pueden renombrar, pero no mover ni borrar"
NOT_EMPTY = "Antes de borrarla, mueve o borra sus subcategorías"
UNKNOWN = "No se encontró la categoría"
UNKNOWN_DESTINATION = "La categoría de destino no existe"
INSIDE_ITSELF = "Una categoría no puede ir dentro de sí misma"
TOO_DEEP = "No puede haber más de tres niveles de categorías"


def _assert_rejected(
    operation: Operation, kind: type[DomainError], message: str, *fields: str
) -> None:
    with pytest.raises(kind) as rejected:
        operation()

    assert rejected.value.message == message
    assert rejected.value.details == ({"fields": list(fields)} if fields else {})


def _move(category_id: str, parent_id: str | None, name: str | None = None) -> Category:
    return TREE.change(category_id, name, Destination(parent_id))


@pytest.mark.parametrize("parent_id", [None, "motor", "distribucion", "catalogos"])
def test_new_category_is_ordinary_and_hangs_where_requested(parent_id: str | None) -> None:
    """AC-002 y AC-003."""
    category = TREE.create("Juntas", parent_id)

    assert category == Category(id=category.id, name="Juntas", parent_id=parent_id, is_system=False)


@pytest.mark.parametrize("name", ["a", "7", "ñ" * 60, "Bombas de aceite"])
def test_extra_spaces_are_removed_before_measuring_the_name(name: str) -> None:
    assert TREE.create(f"  {name.replace(' ', '   ')} ", None).name == name
    assert TREE.change("correas", f"  {name.replace(' ', '   ')} ", None).name == name


@pytest.mark.parametrize("name", ["", "   ", "a" * 61, "¿?...", "-"])
def test_invalid_name_is_rejected(name: str) -> None:
    """AC-204."""
    _assert_rejected(lambda: TREE.create(name, None), ValidationError, BAD_NAME, "name")
    _assert_rejected(lambda: TREE.change("correas", name, None), ValidationError, BAD_NAME, "name")


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("Batería, carga y arranque", "bateria-carga-y-arranque"),
        ("ABS/ESP", "abs-esp"),
        ("Turbo–admisión", "turbo-admision"),  # noqa: RUF001  (un signo que no es ASCII)
        ("(Pingüino) Caña", "pinguino-cana"),
        ("2ª mano", "2a-mano"),
    ],
)
def test_slug_has_no_capitals_accents_or_signs(name: str, slug: str) -> None:
    assert Category(id="x", name=name).slug == slug


@pytest.mark.parametrize("name", ["distribucion", " DISTRIBUCIÓN ", "Distribución."])
def test_name_that_only_looks_different_is_taken(name: str) -> None:
    """AC-101."""
    _assert_rejected(lambda: TREE.create(name, "motor"), ConflictError, NAME_TAKEN, "name")
    _assert_rejected(
        lambda: TREE.change("lubricacion", name, None), ConflictError, NAME_TAKEN, "name"
    )


def test_main_categories_cannot_share_a_name_either() -> None:
    _assert_rejected(lambda: TREE.create("motor", None), ConflictError, NAME_TAKEN, "name")


def test_correcting_a_name_does_not_clash_with_itself() -> None:
    """AC-101."""
    assert TREE.change("distribucion", "DISTRIBUCIÓN", None).name == "DISTRIBUCIÓN"


@pytest.mark.parametrize("parent_id", [None, "frenos", "distribucion"])
def test_name_is_free_in_any_other_place(parent_id: str | None) -> None:
    """AC-102."""
    assert TREE.create("Distribución", parent_id).parent_id == parent_id


@pytest.mark.parametrize(
    ("category_id", "parent_id"),
    [
        ("distribucion", "frenos"),
        ("correas", "tambores"),
        ("catalogos", "motor"),
        ("llaves", "frenos"),
        ("llaves", None),
    ],
    ids=["with_a_child", "alone", "main", "with_two_children", "to_the_top"],
)
def test_category_that_fits_is_moved(category_id: str, parent_id: str | None) -> None:
    """AC-005 y AC-110: solo cambia ella. Lo que contiene sigue colgando de ella."""
    assert _move(category_id, parent_id) == replace(TREE.get(category_id), parent_id=parent_id)


@pytest.mark.parametrize(
    "operation",
    [
        lambda: TREE.create("Dentadas", "correas"),
        lambda: _move("tambores", "correas"),
        lambda: _move("distribucion", "tambores"),
        lambda: _move("herramientas", "motor"),
    ],
    ids=["new", "alone", "with_a_child", "with_its_longest_branch"],
)
def test_fourth_level_is_rejected(operation: Operation) -> None:
    """AC-103."""
    _assert_rejected(operation, ValidationError, TOO_DEEP, "parent_id")


@pytest.mark.parametrize("parent_id", ["herramientas", "llaves", "llaves-fijas"])
@pytest.mark.parametrize("name", [None, "Utillaje"])
def test_category_does_not_go_inside_itself(parent_id: str, name: str | None) -> None:
    """AC-104: se explica asi aunque ademas pase de tres niveles."""
    _assert_rejected(
        lambda: _move("herramientas", parent_id, name), ValidationError, INSIDE_ITSELF, "parent_id"
    )


def test_name_is_checked_at_the_destination() -> None:
    """AC-105."""
    tree = CategoryTree(
        [
            Category(id="motor", name="Motor", is_system=True),
            Category(id="sensores-motor", name="Sensores", parent_id="motor"),
            Category(id="culata", name="Culata", parent_id="motor"),
            Category(id="frenos", name="Frenos", is_system=True),
            Category(id="sensores-frenos", name="Sensores", parent_id="frenos"),
        ]
    )
    brakes = Destination("frenos")

    _assert_rejected(
        lambda: tree.change("sensores-motor", None, brakes), ConflictError, NAME_TAKEN, "parent_id"
    )
    _assert_rejected(
        lambda: tree.change("culata", "Sensores", brakes), ConflictError, NAME_TAKEN, "name"
    )
    renamed = tree.change("sensores-motor", "Culata", brakes)
    assert (renamed.name, renamed.parent_id) == ("Culata", "frenos")


@pytest.mark.parametrize("category_id", ["motor", "distribucion"])
def test_repeating_a_change_leaves_the_category_as_it_was(category_id: str) -> None:
    """AC-106: tampoco cuenta como mover una del sistema."""
    category = TREE.get(category_id)

    assert _move(category_id, category.parent_id, category.name) == category
    assert TREE.change(category_id, None, None) == category


def test_system_category_can_be_renamed() -> None:
    """AC-004."""
    renamed = TREE.change("climatizacion", "Aire y calefacción", None)

    assert renamed == Category(id="climatizacion", name="Aire y calefacción", is_system=True)


def test_system_category_is_neither_moved_nor_deleted() -> None:
    """AC-202: aunque no tenga subcategorias."""
    _assert_rejected(
        lambda: _move("climatizacion", "motor"), ConflictError, SYSTEM_IS_FIXED, "parent_id"
    )
    _assert_rejected(lambda: TREE.ensure_deletable("climatizacion"), ConflictError, SYSTEM_IS_FIXED)


def test_only_an_empty_category_can_be_deleted() -> None:
    """AC-006 y AC-203."""
    TREE.ensure_deletable("correas")
    TREE.ensure_deletable("catalogos")

    _assert_rejected(lambda: TREE.ensure_deletable("distribucion"), ConflictError, NOT_EMPTY)


def test_replacement_is_another_existing_category() -> None:
    """AC-209: vale cualquiera, tambien una del sistema o de otra rama."""
    TREE.ensure_can_replace("correas", "frenos")
    TREE.ensure_can_replace("correas", "llaves-de-vaso")

    for replacement_id, message in (
        ("correas", "Elige una categoría distinta de la que vas a borrar"),
        ("nadie", "La categoría elegida no existe"),
    ):
        _assert_rejected(
            partial(TREE.ensure_can_replace, "correas", replacement_id),
            ValidationError,
            message,
            "replacement_id",
        )


@pytest.mark.parametrize(
    "operation",
    [
        lambda: TREE.get("nadie"),
        lambda: TREE.change("nadie", "Otra", None),
        lambda: TREE.ensure_deletable("nadie"),
    ],
    ids=["get", "change", "delete"],
)
def test_unknown_category_is_not_found(operation: Operation) -> None:
    """AC-205."""
    _assert_rejected(operation, NotFoundError, UNKNOWN)


@pytest.mark.parametrize(
    "operation",
    [lambda: TREE.create("Otra", "nadie"), lambda: _move("correas", "nadie")],
    ids=["create", "move"],
)
def test_unknown_destination_is_rejected(operation: Operation) -> None:
    """AC-205."""
    _assert_rejected(operation, ValidationError, UNKNOWN_DESTINATION, "parent_id")
