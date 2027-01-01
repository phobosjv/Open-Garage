"""Comprobaciones automaticas de una traduccion (ADR-0030, AC-403).

Comparan cada texto con su original: lo que no se traduce (codigos, siglas, numeros y
unidades) sigue igual, y cada termino del glosario se traduce siempre como dice el glosario.
"""

from __future__ import annotations

import csv
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

GLOSSARY = Path(__file__).with_name("glossary.csv")

# Siglas y codigos: empiezan por una mayuscula y no tienen minusculas.
ACRONYM = re.compile(r"(?<![A-Za-z0-9])[A-Z][A-Z0-9]*(?:/[A-Z0-9]+)*(?![A-Za-z0-9])")
NUMBER = re.compile(r"\d+")
UNIT = re.compile(
    r"(?<=\d)\s?(mV|V|Volts?|volts?|mA|kPa|Pa|bar|psi|kHz|Hz|ms|°C|°F|%|L|rpm|RPM|Ω|ohms?|km/h|mph|Nm|kW|g/s)"
    r"(?![A-Za-z])"
)
SAME_UNIT = {
    "Volt": "V",
    "Volts": "V",
    "volt": "V",
    "volts": "V",
    "RPM": "rpm",
    "ohm": "Ω",
    "ohms": "Ω",
}
ENGLISH_WORD = re.compile(r"[a-z]{3,}")


@dataclass(frozen=True)
class Term:
    """Un termino del glosario. Su traduccion vale si el texto contiene una de las formas."""

    en: str
    es: tuple[str, ...]
    pattern: re.Pattern[str]


def load_glossary(path: Path = GLOSSARY) -> tuple[Term, ...]:
    with path.open(encoding="utf-8", newline="") as file:
        return glossary_from_rows(csv.DictReader(file))


def glossary_from_rows(rows: Sequence[dict[str, str]] | csv.DictReader[str]) -> tuple[Term, ...]:
    """Los mas largos primero: «spark plug» se mira antes que «plug»."""
    terms = [_term(row["en"].strip(), row["es"]) for row in rows]
    return tuple(sorted(terms, key=lambda term: -len(term.en)))


def problems(en: str, es: str, glossary: Sequence[Term], limit: int) -> list[str]:
    """Lo que falla en la traduccion `es` del texto `en`. Vacia si esta bien."""
    if not es.strip():
        return ["sin traducir"]
    found = _shape(en, es, limit)
    rest, missing = _glossary(en, es.lower(), glossary)
    found += missing
    found += _kept(_acronyms(rest), _acronyms(es), "siglas o códigos")
    found += _same(NUMBER.findall(rest), NUMBER.findall(es), "los números")
    found += _same(_units(rest), _units(es), "las unidades")
    return found


def _shape(en: str, es: str, limit: int) -> list[str]:
    found = []
    if es != " ".join(es.split()):
        found.append("espacios de más o saltos de línea")
    if len(es) > limit:
        found.append(f"más de {limit} caracteres")
    if es == en and ENGLISH_WORD.search(en):
        found.append("igual que el original")
    if (es.count("("), es.count(")")) != (en.count("("), en.count(")")):
        found.append("cambian los paréntesis")
    return found


def _glossary(en: str, es: str, glossary: Sequence[Term]) -> tuple[str, list[str]]:
    """Lo que queda del original sin los terminos del glosario, y los mal traducidos."""
    missing = []
    for term in glossary:
        if term.pattern.search(en):
            en = term.pattern.sub(" ", en)
            if not any(form in es for form in term.es):
                missing.append(f"«{term.en}» se traduce «{'» o «'.join(term.es)}»")
    return en, missing


def _kept(original: list[str], translated: list[str], what: str) -> list[str]:
    lost = sorted(set(original) - set(translated))
    return [f"faltan {what}: {', '.join(lost)}"] if lost else []


def _same(original: list[str], translated: list[str], what: str) -> list[str]:
    if Counter(original) == Counter(translated):
        return []
    return [f"cambian {what}: {' '.join(original) or '-'} → {' '.join(translated) or '-'}"]


def _acronyms(text: str) -> list[str]:
    """Una letra sola no es una sigla: la «A» de «sensor A», la «V» de los voltios."""
    return [found for found in ACRONYM.findall(text) if len(found) > 1]


def _units(text: str) -> list[str]:
    return [SAME_UNIT.get(unit, unit) for unit in UNIT.findall(text)]


def _term(en: str, es: str) -> Term:
    forms = tuple(form.strip().lower() for form in es.split("|") if form.strip())
    if not en or not forms:
        raise ValueError(f"Glosario: fila incompleta: {en or es}")
    words = r"\s+".join(re.escape(word) for word in en.split())
    # Las siglas se distinguen por las mayusculas; las palabras, no, y valen en plural.
    if en.upper() == en:
        return Term(en, forms, re.compile(rf"(?<![A-Za-z0-9]){words}(?![A-Za-z0-9])"))
    pattern = re.compile(rf"(?<![A-Za-z0-9]){words}(?:s|es)?(?![A-Za-z0-9])", re.IGNORECASE)
    return Term(en, forms, pattern)
