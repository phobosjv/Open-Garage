"""Un codigo de averia del catalogo, comun a todos los talleres (OBD-R001 a OBD-R005, OBD-R009)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import NotRequired, TypedDict, Unpack

from app.contexts.obd.domain.values import (
    Cause,
    CodeKey,
    Language,
    Origin,
    Symptom,
    System,
    Text,
    also_for,
    brand_key_of,
    system_of,
    valid_brand,
    valid_causes,
    valid_code,
    valid_description,
    valid_symptoms,
    valid_title,
)
from app.shared.errors import ConflictError, NotFoundError
from app.shared.ids import new_id

# Lo que guarda cada texto. Su original en ingles va con el.
_FIELDS = {
    Text.TITLE: ("title", "title_en"),
    Text.DESCRIPTION: ("description", "description_en"),
    Text.CAUSES: ("causes",),
    Text.SYMPTOMS: ("symptoms",),
}


class TroubleCodeNotFoundError(NotFoundError):
    def __init__(self) -> None:
        super().__init__("No se encontró el código")


class TroubleCodeExistsError(ConflictError):
    """El catalogo es publico: decir cual es no revela nada de otro taller.

    Sin `existing_id` cuando lo rechaza la base de datos, que no dice cual es.
    """

    def __init__(self, existing_id: str | None = None) -> None:
        details: dict[str, object] = {} if existing_id is None else {"existing_id": existing_id}
        super().__init__("Ese código ya existe", details)


class NewTroubleCode(TypedDict):
    code: str
    brand: NotRequired[str | None]
    title: str
    description: NotRequired[str | None]
    causes: NotRequired[Sequence[Cause] | None]
    symptoms: NotRequired[Sequence[Symptom] | None]


class TroubleCodeChanges(TypedDict, total=False):
    """Lo que no esta no cambia. `None` vacia. El codigo y la marca no se cambian (OBD-R002)."""

    title: str
    description: str | None
    causes: Sequence[Cause] | None
    symptoms: Sequence[Symptom] | None


@dataclass(frozen=True, kw_only=True)
class TroubleCode:
    """`translated` son los textos que aun son traduccion automatica; `edited`, los que ha
    corregido el `admin` (OBD-R004, OBD-R005). Un texto no esta nunca en los dos.
    """

    id: str
    code: str
    brand: str | None = None
    title: str
    title_en: str | None = None
    description: str | None = None
    description_en: str | None = None
    causes: tuple[Cause, ...] = ()
    symptoms: tuple[Symptom, ...] = ()
    origin: Origin
    translated: frozenset[Text] = field(default_factory=frozenset)
    edited: frozenset[Text] = field(default_factory=frozenset)
    edited_at: datetime | None = None
    catalog_version: str | None = None

    @classmethod
    def create(cls, **data: Unpack[NewTroubleCode]) -> TroubleCode:
        """Lo añade el `admin`: no tiene nada traducido."""
        return cls(
            id=new_id(),
            code=data["code"],
            brand=data.get("brand"),
            title=data["title"],
            description=data.get("description"),
            causes=tuple(data.get("causes") or ()),
            symptoms=tuple(data.get("symptoms") or ()),
            origin=Origin.ADMIN,
        )._checked()

    @property
    def key(self) -> CodeKey:
        return CodeKey(self.code, self.brand_key)

    @property
    def brand_key(self) -> str:
        return brand_key_of(self.brand)

    @property
    def system(self) -> System:
        return system_of(self.code)

    @property
    def also_for(self) -> tuple[str, ...]:
        return also_for(self.brand_key)

    @property
    def is_machine_translation(self) -> bool:
        """Mientras le quede algun texto traducido que el `admin` no haya corregido."""
        return bool(self.translated)

    @property
    def description_language(self) -> Language | None:
        """En ingles solo la que llego del catalogo y aun no se ha traducido (OBD-R003)."""
        if self.description is None:
            return None
        written_in_spanish = Text.DESCRIPTION in self.translated | self.edited
        if written_in_spanish or self.description_en is None:
            return Language.SPANISH
        return Language.ENGLISH

    def corrected(self, changes: TroubleCodeChanges, now: datetime) -> TroubleCode:
        """Cada texto que llega cuenta como corregido, tambien si ya estaba asi (OBD-R005).

        El original en ingles del titulo se conserva: con el se sigue encontrando.
        """
        if not changes:
            return self
        texts = frozenset(Text(name) for name in changes)
        return replace(
            self,
            title=changes.get("title", self.title),
            description=(
                changes.get("description") if Text.DESCRIPTION in texts else self.description
            ),
            causes=tuple(changes.get("causes") or ()) if Text.CAUSES in texts else self.causes,
            symptoms=(
                tuple(changes.get("symptoms") or ()) if Text.SYMPTOMS in texts else self.symptoms
            ),
            translated=self.translated - texts,
            edited=self.edited | texts,
            edited_at=now,
        )._checked()

    def updated_by(self, newer: TroubleCode) -> TroubleCode:
        """Una version nueva del catalogo: cambia lo que el `admin` no ha corregido (OBD-R005).

        `newer` es el mismo codigo, tal como lo trae esa version. Uno que ha añadido el `admin`
        es todo suyo, y no cambia.
        """
        if self.origin is Origin.ADMIN:
            return self
        kept = self.edited
        taken = {
            name: getattr(newer, name)
            for text, names in _FIELDS.items()
            if text not in kept
            for name in names
        }
        return replace(
            self,
            **taken,
            translated=newer.translated - kept,
            catalog_version=newer.catalog_version,
        )

    def _checked(self) -> TroubleCode:
        return replace(
            self,
            code=valid_code(self.code),
            brand=valid_brand(self.brand),
            title=valid_title(self.title),
            description=valid_description(self.description),
            causes=valid_causes(self.causes),
            symptoms=valid_symptoms(self.symptoms),
        )


@dataclass(frozen=True, kw_only=True)
class CodeSummary:
    """Un codigo en una lista de resultados."""

    id: str
    code: str
    brand: str | None
    title: str

    @property
    def also_for(self) -> tuple[str, ...]:
        return also_for(brand_key_of(self.brand))
