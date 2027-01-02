"""Prepara el catalogo de codigos de averia (ADR-0030). Se usa desde backend/, con
`PYTHONPATH=tools uv run python -m obd_catalog` y una de estas ordenes:

    pending FUENTES [--sample] [--limit N] -o tanda.json
    accept tanda.json --batch 2027-01-01-muestra
    review FUENTES -o muestra.html
    status FUENTES
    export FUENTES -o ../alembic/versions/FECHA_codigos_de_averia.jsonl

FUENTES son `--obdex`, `--brands` y `--obdb`: los .tar.gz de OBDex, de Wal33D/dtc-database y de
cada marca de OBDb con lista propia (ADR-0032), descargados de GitHub en el commit que se quiera.
De OBDb solo entran los codigos que la lista de marca no trae.

«pending» escribe los textos aun sin traducir; se rellena «es» en cada uno, y «accept» guarda en
la memoria los que pasan las comprobaciones. Los que no, los dice y no los guarda. «review» hace
la pagina con la que el propietario revisa la muestra. «export» escribe el fichero de datos que
carga la migracion, y solo si todo esta traducido.
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from obd_catalog.catalog import MANUFACTURER_LIST, OBDB, OBDEX, catalog_rows, write_catalog
from obd_catalog.checks import load_glossary, problems
from obd_catalog.memory import LIMITS, Translation, load, save, texts_of
from obd_catalog.sources import (
    SourceCode,
    SourceError,
    missing_from,
    read_manufacturer_list,
    read_obdb,
    read_obdex,
)

# Los que revisa el propietario antes de traducir el resto (AC-404): comunes, con diesel.
_SAMPLE_CODES = """
P0300 P0301 P0351 P0325 P0171 P0172 P0420 P0130 P0133 P0135 P0101 P0106 P0113 P0128 P0117
P0335 P0340 P0016 P0011 P0401 P0403 P0442 P0087 P0093 P0191 P0201 P0380 P0670 P0234 P0299
P2002 P2463 P242F P20EE P0121 P0507 P0500 P0700 P0562 P0606 U0100 U0121 U0001 C0035 B0001
"""
SAMPLE = tuple(_SAMPLE_CODES.split())
SAMPLE_BRANDS = (
    ("P1136", "Volkswagen"),
    ("P1000", "Ford"),
    ("P1349", "Toyota"),
    ("P1220", "Mercedes-Benz"),
    ("P1187", "BMW"),
)
SYSTEMS = {
    "powertrain": "motor y cambio",
    "chassis": "chasis",
    "body": "carrocería",
    "network": "comunicaciones",
}
LIKELIHOODS = {"high": "alta", "medium": "media", "low": "baja"}


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        result: int = args.run(args)
    except SourceError as error:
        print(error, file=sys.stderr)
        return 1
    return result


def _pending(args: argparse.Namespace) -> int:
    memory = load()
    texts = [text for text in texts_of(_codes(args, args.sample)) if text.en not in memory]
    chosen = texts[: args.limit]
    batch = [{"kind": text.kind, "en": text.en, "es": ""} for text in chosen]
    args.output.write_text(_json(batch), encoding="utf-8", newline="\n")
    print(f"{len(chosen)} textos sin traducir en {args.output}; quedan {len(texts) - len(chosen)}")
    return 0


def _accept(args: argparse.Namespace) -> int:
    glossary, memory = load_glossary(), load()
    entries = json.loads(args.batch_file.read_text(encoding="utf-8"))
    failed = 0
    for entry in entries:
        kind, en, es = entry["kind"], entry["en"], entry["es"]
        found = problems(en, es, glossary, LIMITS[kind])
        if found:
            failed += 1
            print(f"✗ {en}\n  {es}\n  {'; '.join(found)}")
        else:
            memory[en] = Translation(kind, en, es, args.batch)
    save(memory)
    print(f"{len(entries) - failed} guardadas, {failed} con problemas")
    return 1 if failed else 0


def _review(args: argparse.Namespace) -> int:
    memory = {en: each.es for en, each in load().items()}
    sections = "".join(_section(code, memory) for code in _codes(args, only_sample=True))
    args.output.write_text(PAGE.format(sections=sections), encoding="utf-8", newline="\n")
    print(f"Página de revisión en {args.output}")
    return 0


def _status(args: argparse.Namespace) -> int:
    memory = load()
    texts = texts_of(_codes(args, only_sample=False))
    for kind in LIMITS:
        of_kind = [text for text in texts if text.kind == kind]
        done = sum(text.en in memory for text in of_kind)
        print(f"{kind}: {done} de {len(of_kind)} traducidos")
    return 0


def _export(args: argparse.Namespace) -> int:
    """Dice de que commit sale cada fuente, para la migracion que lo carga."""
    obdex, brand_list = read_obdex(args.obdex), read_manufacturer_list(args.brands)
    obdb = [read_obdb(archive) for archive in args.obdb]
    by_origin = {
        OBDEX: obdex.codes,
        MANUFACTURER_LIST: brand_list.codes,
        OBDB: missing_from([code for each in obdb for code in each.codes], brand_list.codes),
    }
    rows = catalog_rows(by_origin, {en: each.es for en, each in load().items()})
    write_catalog(rows, args.output)
    counts = ", ".join(f"{len(codes)} de {origin}" for origin, codes in by_origin.items())
    print(f"{len(rows)} códigos en {args.output}: {counts}")
    print(f"OBDex {obdex.version}\nLista de marca {brand_list.version}")
    for each in obdb:
        print(f"OBDb, {each.codes[0].brand} {each.version}")
    return 0


def _codes(args: argparse.Namespace, only_sample: bool) -> list[SourceCode]:
    brand_list = read_manufacturer_list(args.brands).codes
    obdb = [code for archive in args.obdb for code in read_obdb(archive).codes]
    codes = [*read_obdex(args.obdex).codes, *brand_list, *missing_from(obdb, brand_list)]
    if not only_sample:
        return codes
    by_key = {(code.code, code.brand): code for code in codes}
    wanted = [(code, None) for code in SAMPLE] + list(SAMPLE_BRANDS)
    missing = [key for key in wanted if key not in by_key]
    if missing:
        raise SystemExit(f"La muestra tiene códigos que no están en las fuentes: {missing}")
    return [by_key[key] for key in wanted]


def _section(code: SourceCode, memory: dict[str, str]) -> str:
    kind = f"de {code.brand}" if code.brand else "genérico"
    rows = [_row("Título", code.title, memory)]
    rows += [
        _row(f"Causa, {LIKELIHOODS.get(cause.likelihood or '', 'sin indicar')}", cause.text, memory)
        for cause in code.causes
    ]
    rows += [_row("Síntoma", symptom, memory) for symptom in code.symptoms]
    heading = f"{code.code} <small>{html.escape(kind)}, {SYSTEMS[code.system]}</small>"
    return f"<section><h2>{heading}</h2><table>{''.join(rows)}</table></section>"


def _row(label: str, en: str, memory: dict[str, str]) -> str:
    es = memory.get(en)
    shown = html.escape(es) if es else '<em class="falta">Sin traducir</em>'
    return f"<tr><th>{label}</th><td>{html.escape(en)}</td><td>{shown}</td></tr>"


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=1) + "\n"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="obd_catalog", description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(required=True)
    pending = _with_sources(commands.add_parser("pending", help="textos sin traducir"))
    pending.add_argument("--sample", action="store_true", help="solo los de la muestra")
    pending.add_argument("--limit", type=int, help="como mucho, estos")
    pending.add_argument("-o", "--output", type=Path, required=True)
    pending.set_defaults(run=_pending)
    accept = commands.add_parser("accept", help="comprueba una tanda y guarda lo que pasa")
    accept.add_argument("batch_file", type=Path)
    accept.add_argument("--batch", required=True, help="nombre de la tanda, con su fecha")
    accept.set_defaults(run=_accept)
    review = _with_sources(commands.add_parser("review", help="página para revisar la muestra"))
    review.add_argument("-o", "--output", type=Path, required=True)
    review.set_defaults(run=_review)
    _with_sources(commands.add_parser("status", help="cuánto falta")).set_defaults(run=_status)
    export = _with_sources(commands.add_parser("export", help="el fichero para la migración"))
    export.add_argument("-o", "--output", type=Path, required=True)
    export.set_defaults(run=_export)
    return parser


def _with_sources(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    parser.add_argument("--obdex", type=Path, required=True, help="el .tar.gz de OBDex")
    parser.add_argument(
        "--brands", type=Path, required=True, help="el .tar.gz de la lista de marca"
    )
    parser.add_argument(
        "--obdb", type=Path, nargs="+", required=True, help="el .tar.gz de cada marca de OBDb"
    )
    return parser


PAGE = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<title>Códigos de avería: muestra de la traducción</title>
<style>
  @page {{ size: A4; margin: 14mm 12mm; }}
  body {{ font: 10pt/1.4 system-ui, sans-serif; color: #1a1a1a; margin: 0; }}
  h1 {{ font-size: 16pt; margin: 0 0 4pt; }}
  p {{ margin: 0 0 10pt; max-width: 60em; }}
  section {{ break-inside: avoid; margin: 0 0 12pt; }}
  h2 {{ font-size: 12pt; margin: 0 0 3pt; }}
  h2 small {{ font-weight: normal; color: #555; }}
  table {{ border-collapse: collapse; width: 100%; table-layout: fixed; }}
  th, td {{ border: 0.5pt solid #bbb; padding: 2pt 4pt; vertical-align: top; text-align: left; }}
  th {{ width: 16%; font-weight: normal; color: #555; }}
  td:last-child {{ font-weight: 600; }}
  .falta {{ color: #a00; }}
</style>
</head>
<body>
<h1>Códigos de avería: muestra de la traducción</h1>
<p>Cada fila tiene el texto original, en inglés, y su traducción. Las descripciones no están: de
momento se verán en inglés. Lo que haya que cambiar, se anota con el código y la fila.</p>
{sections}
</body>
</html>
"""


if __name__ == "__main__":
    sys.exit(main())
