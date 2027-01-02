"""Lo que vale en un codigo de averia (OBD-R002, OBD-R003 y OBD-R009).

Un error nunca repite lo escrito (DATA-R002).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.shared.errors import ValidationError
from app.shared.text import comparable

MAX_BRAND_LENGTH = 40
MAX_TITLE_LENGTH = 200
MAX_DESCRIPTION_LENGTH = 3_000
MAX_ITEMS = 10
MAX_ITEM_LENGTH = 300

_CODE = re.compile(r"[PCBU][0-3][0-9A-F]{3}")

# Fijas: cambiarlas exige otro ADR (ADR-0031, ADR-0032). Por la marca en la forma de compararla.
_GROUPS: dict[str, tuple[str, ...]] = {
    "volkswagen": ("Audi", "Cupra", "Seat", "Skoda"),
    "peugeot": ("Citroën",),
}


def invalid(message: str, field: str) -> ValidationError:
    return ValidationError(message, {"fields": [field]})


class System(StrEnum):
    """Sale de la primera letra del codigo."""

    POWERTRAIN = "powertrain"
    CHASSIS = "chassis"
    BODY = "body"
    NETWORK = "network"


_SYSTEMS = {
    "P": System.POWERTRAIN,
    "C": System.CHASSIS,
    "B": System.BODY,
    "U": System.NETWORK,
}


class Likelihood(StrEnum):
    """En el orden en que se muestran las causas."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


_RANKS = {likelihood: rank for rank, likelihood in enumerate(Likelihood)}


class Origin(StrEnum):
    """De donde salen los textos de un codigo (OBD-R004)."""

    OBDEX = "obdex"
    MANUFACTURER_LIST = "manufacturer_list"
    OBDB = "obdb"
    ADMIN = "admin"


class Text(StrEnum):
    """Cada texto que puede ser una traduccion o estar corregido, por separado (OBD-R005)."""

    TITLE = "title"
    DESCRIPTION = "description"
    CAUSES = "causes"
    SYMPTOMS = "symptoms"


class Language(StrEnum):
    SPANISH = "es"
    ENGLISH = "en"


@dataclass(frozen=True)
class Cause:
    """`text_en` es el original, si es una traduccion."""

    text: str
    likelihood: Likelihood | None = None
    text_en: str | None = None

    @property
    def rank(self) -> int:
        return len(_RANKS) if self.likelihood is None else _RANKS[self.likelihood]


@dataclass(frozen=True)
class Symptom:
    text: str
    text_en: str | None = None


@dataclass(frozen=True)
class CodeKey:
    """El codigo y la marca en la forma de compararla. Vacia en los genericos (OBD-R002)."""

    code: str
    brand_key: str

    @classmethod
    def of(cls, code: str, brand: str | None) -> CodeKey:
        return cls(code, brand_key_of(brand))


def brand_key_of(brand: str | None) -> str:
    return "" if brand is None else comparable(brand)


def also_for(brand_key: str) -> tuple[str, ...]:
    """Las otras marcas para las que vale un codigo de esta (OBD-R009)."""
    return _GROUPS.get(brand_key, ())


def system_of(code: str) -> System:
    return _SYSTEMS[code[0]]


def valid_code(text: str) -> str:
    """En mayusculas y sin espacios: «p1 234» es «P1234»."""
    cleaned = "".join(text.split()).upper()
    if not _CODE.fullmatch(cleaned):
        raise invalid(
            "El código debe ser una letra P, C, B o U, una cifra del 0 al 3 "
            "y tres cifras o letras de la A a la F",
            "code",
        )
    return cleaned


def valid_brand(text: str | None) -> str | None:
    """Sin marca es generico. Una que no se puede comparar se confundiria con el generico."""
    if text is None:
        return None
    cleaned = " ".join(text.split())
    if len(cleaned) > MAX_BRAND_LENGTH or not comparable(cleaned).strip("+"):
        raise invalid(
            f"La marca debe tener entre 1 y {MAX_BRAND_LENGTH} caracteres, "
            "con alguna letra o número",
            "brand",
        )
    return cleaned


def valid_title(text: str) -> str:
    cleaned = " ".join(text.split())
    if not 1 <= len(cleaned) <= MAX_TITLE_LENGTH:
        raise invalid(f"El título debe tener entre 1 y {MAX_TITLE_LENGTH} caracteres", "title")
    return cleaned


def valid_description(text: str | None) -> str | None:
    """Conserva los saltos de linea. En blanco es como no tenerla."""
    cleaned = several_lines(text or "")
    if len(cleaned) > MAX_DESCRIPTION_LENGTH:
        raise invalid(
            f"La descripción no puede pasar de {MAX_DESCRIPTION_LENGTH} caracteres", "description"
        )
    return cleaned or None


def valid_causes(causes: Sequence[Cause] | None) -> tuple[Cause, ...]:
    """De la mas a la menos probable. Con la misma, en el orden en que llegan."""
    checked = [
        Cause(_valid_item(cause.text, "causes", "Cada causa"), cause.likelihood, cause.text_en)
        for cause in _at_most_ten(causes or (), "causes", "causas")
    ]
    return tuple(sorted(checked, key=lambda cause: cause.rank))


def valid_symptoms(symptoms: Sequence[Symptom] | None) -> tuple[Symptom, ...]:
    return tuple(
        Symptom(_valid_item(symptom.text, "symptoms", "Cada síntoma"), symptom.text_en)
        for symptom in _at_most_ten(symptoms or (), "symptoms", "síntomas")
    )


def several_lines(text: str) -> str:
    """Sin espacios en los extremos ni repetidos, pero con sus saltos de linea."""
    return "\n".join(" ".join(line.split()) for line in text.strip().splitlines())


def _at_most_ten[Item](items: Sequence[Item], field: str, label: str) -> Sequence[Item]:
    if len(items) > MAX_ITEMS:
        raise invalid(f"Como mucho {MAX_ITEMS} {label}", field)
    return items


def _valid_item(text: str, field: str, label: str) -> str:
    cleaned = " ".join(text.split())
    if not 1 <= len(cleaned) <= MAX_ITEM_LENGTH:
        raise invalid(f"{label} debe tener entre 1 y {MAX_ITEM_LENGTH} caracteres", field)
    return cleaned
