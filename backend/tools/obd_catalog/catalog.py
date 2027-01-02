"""El fichero de datos del catalogo, que carga la migracion (ADR-0030, punto 5).

Una linea JSON por codigo, con sus textos en español y su original en ingles. Son datos en bruto:
el identificador, las claves para comparar y buscar y el sistema los calcula la migracion, con su
propia copia de las reglas, como la de los modelos de partida.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path

from obd_catalog.memory import texts_of
from obd_catalog.sources import SourceCode, SourceError

# Cada fuente, con el nombre que le da `origin` (obd_contracts.md).
OBDEX = "obdex"
MANUFACTURER_LIST = "manufacturer_list"
OBDB = "obdb"

Row = dict[str, object]


def catalog_rows(
    by_origin: Mapping[str, Sequence[SourceCode]], spanish: Mapping[str, str]
) -> list[Row]:
    """Por codigo y, con el mismo, primero el generico y despues por marca.

    `spanish` es la traduccion de cada texto en ingles. Sin alguna, no hay fichero.
    """
    codes = [(origin, code) for origin, of_origin in by_origin.items() for code in of_origin]
    _ensure_translated([code for _, code in codes], spanish)
    _ensure_unique([code for _, code in codes])
    ordered = sorted(codes, key=lambda each: (each[1].code, each[1].brand or ""))
    return [_row(code, origin, spanish) for origin, code in ordered]


def write_catalog(rows: Sequence[Row], path: Path) -> None:
    """Con saltos de linea de Unix y las letras tal cual, para que se lea en el historial."""
    with path.open("w", encoding="utf-8", newline="\n") as file:
        file.writelines(f"{json.dumps(row, ensure_ascii=False, sort_keys=True)}\n" for row in rows)


def _row(code: SourceCode, origin: str, spanish: Mapping[str, str]) -> Row:
    """La descripcion va solo en ingles: su traduccion llega despues, por tandas."""
    translated = ["title"]
    translated += ["causes"] if code.causes else []
    translated += ["symptoms"] if code.symptoms else []
    return {
        "code": code.code,
        "brand": code.brand,
        "origin": origin,
        "title": spanish[code.title],
        "title_en": code.title,
        "description_en": code.description,
        "causes": [
            {"text": spanish[cause.text], "text_en": cause.text, "likelihood": cause.likelihood}
            for cause in code.causes
        ],
        "symptoms": [{"text": spanish[symptom], "text_en": symptom} for symptom in code.symptoms],
        "translated": translated,
    }


def _ensure_translated(codes: Sequence[SourceCode], spanish: Mapping[str, str]) -> None:
    missing = sum(text.en not in spanish for text in texts_of(codes))
    if missing:
        raise SourceError(f"Faltan {missing} textos por traducir: sácalos con «pending»")


def _ensure_unique(codes: Sequence[SourceCode]) -> None:
    """El codigo y la marca no se repiten (OBD-R002)."""
    times = Counter((code.code, code.brand) for code in codes)
    repeated = [key for key, count in times.items() if count > 1]
    if repeated:
        code, brand = repeated[0]
        raise SourceError(
            f"{len(repeated)} códigos salen repetidos, como {code} de {brand or 'genérico'}"
        )
