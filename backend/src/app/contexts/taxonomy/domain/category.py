"""El arbol de categorias: que nombres valen y que cambios admite (TAX-R001 a TAX-R007).

Casi todas las reglas dependen de las demas categorias, asi que los cambios se piden al arbol.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace

from app.shared.errors import ConflictError, NotFoundError, ValidationError
from app.shared.ids import new_id
from app.shared.text import plain

MAX_NAME_LENGTH = 60
MAX_LEVELS = 3

_SYSTEM_IS_FIXED = "Las categorías del sistema se pueden renombrar, pero no mover ni borrar"


class CategoryNotFoundError(NotFoundError):
    def __init__(self) -> None:
        super().__init__("No se encontró la categoría")


class CategoryNameTakenError(ConflictError):
    """`field` es lo que hay que corregir: el nombre o, si solo se movia, el destino."""

    def __init__(self, field: str) -> None:
        super().__init__("Ya hay una categoría con ese nombre en ese lugar", {"fields": [field]})


def _invalid_destination(message: str) -> ValidationError:
    return ValidationError(message, {"fields": ["parent_id"]})


def _invalid_replacement(message: str) -> ValidationError:
    return ValidationError(message, {"fields": ["replacement_id"]})


def _slugify(name: str) -> str:
    return "-".join(re.findall(r"[a-z0-9]+", plain(name)))


def _valid_name(text: str) -> str:
    name = " ".join(text.split())
    if len(name) > MAX_NAME_LENGTH or not _slugify(name):
        raise ValidationError(
            f"El nombre debe tener entre 1 y {MAX_NAME_LENGTH} caracteres, "
            "con alguna letra o número",
            {"fields": ["name"]},
        )
    return name


@dataclass(frozen=True, kw_only=True)
class Category:
    id: str
    name: str
    parent_id: str | None = None  # None: es principal
    is_system: bool = False

    @property
    def slug(self) -> str:
        """Dos nombres con el mismo `slug` cuentan como el mismo (TAX-R004)."""
        return _slugify(self.name)


@dataclass(frozen=True)
class Destination:
    """Adonde se mueve una categoria. Con `None`, al primer nivel."""

    parent_id: str | None


class CategoryTree:
    """El arbol tal como esta. Devuelve la categoria nueva o cambiada, pero no la guarda."""

    def __init__(self, categories: Iterable[Category]) -> None:
        self._by_id = {category.id: category for category in categories}

    def get(self, category_id: str) -> Category:
        category = self._by_id.get(category_id)
        if category is None:
            raise CategoryNotFoundError
        return category

    def create(self, name: str, parent_id: str | None) -> Category:
        category = Category(id=new_id(), name=_valid_name(name), parent_id=parent_id)
        self._ensure_fits(category.id, parent_id)
        self._ensure_name_is_free(category, field="name")
        return category

    def change(
        self, category_id: str, name: str | None, destination: Destination | None
    ) -> Category:
        """Con `None`, ese dato se queda como esta.

        El nombre se comprueba el ultimo: tiene que estar libre en el destino, no donde estaba.
        """
        before = self.get(category_id)
        after = before if name is None else replace(before, name=_valid_name(name))
        if destination is not None and destination.parent_id != before.parent_id:
            if before.is_system:
                raise ConflictError(_SYSTEM_IS_FIXED, {"fields": ["parent_id"]})
            self._ensure_fits(category_id, destination.parent_id)
            after = replace(after, parent_id=destination.parent_id)
        self._ensure_name_is_free(after, field="parent_id" if name is None else "name")
        return after

    def ensure_deletable(self, category_id: str) -> None:
        if self.get(category_id).is_system:
            raise ConflictError(_SYSTEM_IS_FIXED)
        if self._children(category_id):
            raise ConflictError("Antes de borrarla, mueve o borra sus subcategorías")

    def ensure_can_replace(self, category_id: str, replacement_id: str) -> None:
        """Si sirve para recibir los documentos de la que se borra (TAX-R002)."""
        if replacement_id == category_id:
            raise _invalid_replacement("Elige una categoría distinta de la que vas a borrar")
        if replacement_id not in self._by_id:
            raise _invalid_replacement("La categoría elegida no existe")

    def _ensure_fits(self, category_id: str, parent_id: str | None) -> None:
        """Con todo lo que cuelga de ella. Una nueva aun no esta en el arbol: ocupa un nivel."""
        if parent_id is not None and parent_id not in self._by_id:
            raise _invalid_destination("La categoría de destino no existe")
        lineage = self._lineage(parent_id)
        if category_id in lineage:
            raise _invalid_destination("Una categoría no puede ir dentro de sí misma")
        if len(lineage) + self._height(category_id) > MAX_LEVELS:
            raise _invalid_destination("No puede haber más de tres niveles de categorías")

    def _ensure_name_is_free(self, category: Category, field: str) -> None:
        siblings = self._children(category.parent_id)
        if any(other.slug == category.slug and other.id != category.id for other in siblings):
            raise CategoryNameTakenError(field)

    def _children(self, parent_id: str | None) -> list[Category]:
        return [category for category in self._by_id.values() if category.parent_id == parent_id]

    def _lineage(self, category_id: str | None) -> list[str]:
        """Los identificadores desde esa categoria hasta su principal."""
        lineage = []
        while category_id is not None:
            lineage.append(category_id)
            category_id = self._by_id[category_id].parent_id
        return lineage

    def _height(self, category_id: str) -> int:
        """Los niveles que ocupa una categoria con sus subcategorias."""
        return 1 + max((self._height(child.id) for child in self._children(category_id)), default=0)
