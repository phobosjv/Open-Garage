"""La memoria de traduccion: cada texto en ingles, una sola vez, con su traduccion (ADR-0030).

Una misma causa sale en muchos codigos, y asi se traduce una vez. Se guarda ordenada, una
linea por texto, para que cada tanda se vea bien en el historial.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

from obd_catalog.sources import MAX_ITEM, MAX_TITLE, SourceCode

MEMORY = Path(__file__).with_name("translations.jsonl")
LIMITS = {"title": MAX_TITLE, "cause": MAX_ITEM, "symptom": MAX_ITEM}


@dataclass(frozen=True)
class Translation:
    kind: str
    en: str
    es: str
    batch: str


@dataclass(frozen=True)
class Text:
    """Un texto que se traduce. Las descripciones, todavia no (ADR-0030)."""

    kind: str
    en: str


def texts_of(codes: Iterable[SourceCode]) -> list[Text]:
    """Cada texto una vez, en el orden del catalogo. Si se repite, manda el limite mas corto."""
    found: dict[str, Text] = {}
    for code in codes:
        for text in _texts(code):
            kept = found.setdefault(text.en, text)
            if LIMITS[text.kind] < LIMITS[kept.kind]:
                found[text.en] = text
    return list(found.values())


def load(path: Path = MEMORY) -> dict[str, Translation]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as file:
        entries = (Translation(**json.loads(line)) for line in file if line.strip())
        return {entry.en: entry for entry in entries}


def save(translations: Mapping[str, Translation], path: Path = MEMORY) -> None:
    lines = (
        json.dumps(asdict(translations[en]), ensure_ascii=False, sort_keys=True)
        for en in sorted(translations)
    )
    with path.open("w", encoding="utf-8", newline="\n") as file:
        file.writelines(f"{line}\n" for line in lines)


def _texts(code: SourceCode) -> list[Text]:
    return [
        Text("title", code.title),
        *(Text("cause", cause.text) for cause in code.causes),
        *(Text("symptom", symptom) for symptom in code.symptoms),
    ]
