"""Las fuentes del catalogo: OBDex y la lista de codigos de marca (ADR-0030), y OBDb (ADR-0032).

Se leen de los .tar.gz tal como los da GitHub, sin descomprimirlos: son datos de fuera, y asi
ninguna ruta del archivo llega al disco. Su version es el commit que GitHub apunta en la
cabecera del archivo. Lo que no cumple los limites de `obd_spec.md` se rechaza aqui, para que
nunca llegue a la migracion.
"""

from __future__ import annotations

import json
import re
import tarfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

import yaml

CODE = re.compile(r"^[PCBU][0-3][0-9A-F]{3}$")
SYSTEMS = {"P": "powertrain", "C": "chassis", "B": "body", "U": "network"}
LIKELIHOODS = ("high", "medium", "low")
MAX_TITLE = 200
MAX_DESCRIPTION = 3000
MAX_ITEMS = 10
MAX_ITEM = 300

# Cada fichero de la lista, con la marca escrita como en los modelos de partida.
BRANDS = {
    "acura": "Acura",
    "bmw": "BMW",
    "buick": "Buick",
    "cadillac": "Cadillac",
    "chevy": "Chevrolet",
    "chrysler": "Chrysler",
    "dodge": "Dodge",
    "ford": "Ford",
    "geo": "Geo",
    "gm": "GM",
    "gmc": "GMC",
    "honda": "Honda",
    "infiniti": "Infiniti",
    "jaguar": "Jaguar",
    "jeep": "Jeep",
    "kia": "Kia",
    "lexus": "Lexus",
    "lincoln": "Lincoln",
    "mazda": "Mazda",
    "mercedes": "Mercedes-Benz",
    "mercury": "Mercury",
    "mitsubishi": "Mitsubishi",
    "nissan": "Nissan",
    "oldsmobile": "Oldsmobile",
    "plymouth": "Plymouth",
    "pontiac": "Pontiac",
    "saturn": "Saturn",
    "subaru": "Subaru",
    "suzuki": "Suzuki",
    "toyota": "Toyota",
    "volkswagen": "Volkswagen",
}
# Los que no dicen su marca: no entran (ADR-0030).
WITHOUT_BRAND = frozenset({"p", "b", "c", "u", "other"})
BRAND_LINE = re.compile(r"^([PCBU][0-9A-F]{4})\s*-\s*(.+)$")
# Las marcas de OBDb con lista propia, escritas como en BRANDS (ADR-0032). Audi y Citroen
# solo apuntan a otra lista, y no hacen falta.
OBDB_BRANDS = frozenset({"Hyundai", "Nissan", "Peugeot", "Volkswagen"})
OBDB_LIST = "dtcs/v1/default.json"
# El mismo lector seguro, hecho en C: el de Python tarda minutos con los 32 MB de OBDex.
SAFE_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


class SourceError(Exception):
    """Una fuente trae algo que el catalogo no admite."""


@dataclass(frozen=True)
class Cause:
    text: str
    likelihood: str | None


@dataclass(frozen=True)
class SourceCode:
    code: str
    brand: str | None
    title: str
    description: str | None = None
    causes: tuple[Cause, ...] = ()
    symptoms: tuple[str, ...] = ()

    @property
    def system(self) -> str:
        return SYSTEMS[self.code[0]]


@dataclass(frozen=True)
class Source:
    version: str
    codes: tuple[SourceCode, ...]


def read_obdex(archive: Path) -> Source:
    with tarfile.open(archive, "r:gz") as tar:
        return obdex_from_archive(tar)


def read_manufacturer_list(archive: Path) -> Source:
    with tarfile.open(archive, "r:gz") as tar:
        return manufacturer_list_from_archive(tar)


def read_obdb(archive: Path) -> Source:
    with tarfile.open(archive, "r:gz") as tar:
        return obdb_from_archive(tar)


def obdex_from_archive(tar: tarfile.TarFile) -> Source:
    codes = [code for _, text in _files(tar, "data/generic", ".yaml") for code in parse_obdex(text)]
    return Source(_version(tar), _sorted(codes))


def manufacturer_list_from_archive(tar: tarfile.TarFile) -> Source:
    codes: list[SourceCode] = []
    for name, text in _files(tar, "data/source-data", "_codes.txt"):
        if name not in WITHOUT_BRAND:
            codes.extend(parse_manufacturer_file(name, text))
    return Source(_version(tar), _sorted(codes))


def obdb_from_archive(tar: tarfile.TarFile) -> Source:
    brand, text = _obdb_list(tar)
    return Source(_version(tar), _sorted(parse_obdb(brand, text)))


def missing_from(codes: Iterable[SourceCode], existing: Iterable[SourceCode]) -> list[SourceCode]:
    """Los de `codes` que `existing` no trae con el mismo codigo y la misma marca, una vez cada uno.

    Las marcas se comparan tal cual: las dos fuentes las escriben con los mismos nombres.
    """
    taken = {(each.code, each.brand) for each in existing}
    kept: list[SourceCode] = []
    for each in codes:
        if (each.code, each.brand) not in taken:
            taken.add((each.code, each.brand))
            kept.append(each)
    return kept


def parse_obdex(text: str) -> list[SourceCode]:
    entries = yaml.load(text, Loader=SAFE_LOADER)  # noqa: S506 - es el lector seguro
    if not isinstance(entries, list):
        raise SourceError("OBDex: se esperaba una lista de códigos")
    return [_obdex_code(entry) for entry in entries]


def parse_manufacturer_file(name: str, text: str) -> list[SourceCode]:
    if name not in BRANDS:
        raise SourceError(f"Lista de marca: «{name}» no está en BRANDS")
    titles: dict[str, str] = {}
    for line in filter(None, (raw.strip() for raw in text.splitlines())):
        found = BRAND_LINE.match(line)
        if found is None:
            raise SourceError(f"Lista de marca, {name}: línea sin código: {line[:60]}")
        code, title = _code(found[1]), _text(found[2], MAX_TITLE, found[1])
        if titles.setdefault(code, title) != title:
            raise SourceError(f"Lista de marca, {name}: {code} tiene dos títulos")
    return [SourceCode(code, BRANDS[name], title) for code, title in titles.items()]


def parse_obdb(brand: str, text: str) -> list[SourceCode]:
    if brand not in OBDB_BRANDS:
        raise SourceError(f"OBDb: «{brand}» no tiene lista propia que usar (ADR-0032)")
    titles: dict[str, str] = {}
    for entry in _obdb_entries(brand, text):
        code, title = _obdb_code(brand, entry)
        if titles.setdefault(code, title) != title:
            raise SourceError(f"OBDb, {brand}: {code} tiene dos títulos")
    return [SourceCode(code, brand, title) for code, title in titles.items()]


def _obdb_entries(brand: str, text: str) -> list[object]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise SourceError(f"OBDb, {brand}: la lista no es JSON") from error
    entries = data.get("codes") if isinstance(data, dict) else None
    if not isinstance(entries, list) or not entries:
        raise SourceError(f"OBDb, {brand}: la lista no trae códigos")
    return entries


def _obdb_code(brand: str, entry: object) -> tuple[str, str]:
    """El codigo y su titulo. Su grupo y su ruta no se usan."""
    if not isinstance(entry, dict):
        raise SourceError(f"OBDb, {brand}: un código no es un objeto")
    code, name = _code(entry.get("code")), entry.get("name")
    if not isinstance(name, str):
        raise SourceError(f"OBDb, {brand}, {code}: falta el título")
    return code, _text(name, MAX_TITLE, code)


def _obdex_code(entry: object) -> SourceCode:
    fields = _mapping(entry, "?")
    code = _code(fields.get("code"))
    description = fields.get("description")
    causes = [_cause(item, code) for item in _items(fields.get("common_causes"), code)]
    return SourceCode(
        code=code,
        brand=None,
        title=_text(_english(fields.get("title"), code), MAX_TITLE, code),
        description=_description(_english(description, code), code) if description else None,
        causes=tuple(sorted(causes, key=_rank)),
        symptoms=tuple(
            _text(_english(item, code), MAX_ITEM, code)
            for item in _items(fields.get("symptoms"), code)
        ),
    )


def _cause(item: object, code: str) -> Cause:
    fields = _mapping(item, code)
    likelihood = fields.get("likelihood")
    if likelihood is not None and likelihood not in LIKELIHOODS:
        raise SourceError(f"OBDex, {code}: probabilidad desconocida")
    text = _text(_english(fields.get("label"), code), MAX_ITEM, code)
    return Cause(text, likelihood if isinstance(likelihood, str) else None)


def _rank(cause: Cause) -> int:
    return LIKELIHOODS.index(cause.likelihood) if cause.likelihood else len(LIKELIHOODS)


def _code(value: object) -> str:
    if not isinstance(value, str) or not CODE.match(value):
        raise SourceError(f"Código no válido: {str(value)[:20]}")
    return value


def _mapping(value: object, code: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise SourceError(f"OBDex, {code}: se esperaba un objeto")
    return {str(key): item for key, item in value.items()}


def _items(value: object, code: str) -> list[object]:
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > MAX_ITEMS:
        raise SourceError(f"OBDex, {code}: causas o síntomas no válidos")
    return value


def _english(value: object, code: str) -> str:
    english = _mapping(value, code).get("en")
    if not isinstance(english, str):
        raise SourceError(f"OBDex, {code}: falta el texto en inglés")
    return english


def _text(value: str, limit: int, code: str) -> str:
    cleaned = " ".join(value.split())
    if not 1 <= len(cleaned) <= limit:
        raise SourceError(f"{code}: un texto no tiene entre 1 y {limit} caracteres")
    return cleaned


def _description(value: str, code: str) -> str | None:
    """Conserva los saltos de linea. Vacia, es como si no la tuviera."""
    lines = (" ".join(line.split()) for line in value.strip().splitlines())
    cleaned = "\n".join(lines)
    if len(cleaned) > MAX_DESCRIPTION:
        raise SourceError(f"{code}: la descripción pasa de {MAX_DESCRIPTION} caracteres")
    return cleaned or None


def _files(tar: tarfile.TarFile, folder: str, suffix: str) -> Iterator[tuple[str, str]]:
    """Los ficheros de esa carpeta, con su nombre sin `suffix`. GitHub antepone otra carpeta."""
    for member in tar:
        parent, _, name = member.name.rpartition("/")
        if member.isfile() and parent.endswith(f"/{folder}") and name.endswith(suffix):
            content = tar.extractfile(member)
            if content is not None:
                yield name.removesuffix(suffix), content.read().decode("utf-8")


def _obdb_list(tar: tarfile.TarFile) -> tuple[str, str]:
    """La marca y su lista. La marca es el repositorio, que GitHub antepone con el commit."""
    for member in tar:
        top, _, rest = member.name.partition("/")
        content = tar.extractfile(member) if member.isfile() and rest == OBDB_LIST else None
        if content is not None:
            return top.rpartition("-")[0], content.read().decode("utf-8")
    raise SourceError(f"OBDb: el archivo no trae {OBDB_LIST}")


def _version(tar: tarfile.TarFile) -> str:
    commit = tar.pax_headers.get("comment", "")
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise SourceError("El archivo no dice de qué commit sale: descárgalo de GitHub")
    return commit


def _sorted(codes: list[SourceCode]) -> tuple[SourceCode, ...]:
    return tuple(sorted(codes, key=lambda each: (each.code, each.brand or "")))
