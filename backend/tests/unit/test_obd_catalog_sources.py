"""La lectura de las fuentes del catalogo de codigos de averia.

ADR-0030 y ADR-0032: AC-401, AC-402 y AC-406.

Con fuentes inventadas y en memoria, sin las de verdad ni el disco.
"""

from __future__ import annotations

import io
import json
import tarfile

import pytest

from obd_catalog.memory import Text, texts_of
from obd_catalog.sources import (
    Cause,
    SourceError,
    manufacturer_list_from_archive,
    missing_from,
    obdb_from_archive,
    obdex_from_archive,
    parse_manufacturer_file,
    parse_obdb,
    parse_obdex,
)

COMMIT = "0123456789abcdef0123456789abcdef01234567"

OBDEX = """
- code: P0999
  category: powertrain
  title: {en: "Invented  Misfire Detected", de: Erfunden}
  description: {en: "First line.\\nSecond   line.", de: Erste}
  common_causes:
    - {id: a, likelihood: low, label: {en: Worn plugs, de: A}}
    - {id: b, likelihood: high, label: {en: Vacuum leak, de: B}}
    - {id: c, label: {en: Bad fuel, de: C}}
  symptoms:
    - {en: Rough idle, de: D}
  repair: {estimated_cost_eur: 100, estimated_hours: 1}
- code: U0999
  category: network
  title: {en: Lost Invented Module, de: E}
"""

OBDB = json.dumps(
    {
        "codes": [
            {"code": "P1999", "name": "Invented  heater voltage too high", "group": "heater"},
            {"code": "U1999", "name": "Invented module lost", "path": "ECU"},
        ]
    }
)


def archive(files: dict[str, str], commit: str = COMMIT, repo: str = "Fuente") -> tarfile.TarFile:
    buffer = io.BytesIO()
    headers = {"comment": commit}
    with tarfile.open(
        fileobj=buffer, mode="w", format=tarfile.PAX_FORMAT, pax_headers=headers
    ) as tar:
        for name, text in files.items():
            data = text.encode("utf-8")
            member = tarfile.TarInfo(f"{repo}-{commit}/{name}")
            member.size = len(data)
            tar.addfile(member, io.BytesIO(data))
    buffer.seek(0)
    return tarfile.open(fileobj=buffer, mode="r")


def test_obdex_gives_english_texts_without_cost_or_hours() -> None:
    first, second = parse_obdex(OBDEX)
    assert (first.code, first.brand, first.system) == ("P0999", None, "powertrain")
    assert first.title == "Invented Misfire Detected"
    assert first.description == "First line.\nSecond line."
    assert first.symptoms == ("Rough idle",)
    assert (second.system, second.description, second.causes) == ("network", None, ())
    assert not hasattr(first, "repair")


def test_causes_go_from_most_to_least_likely() -> None:
    causes = parse_obdex(OBDEX)[0].causes
    assert causes == (
        Cause("Vacuum leak", "high"),
        Cause("Worn plugs", "low"),
        Cause("Bad fuel", None),
    )


@pytest.mark.parametrize(
    "wrong",
    [
        OBDEX.replace("P0999", "P4999"),
        OBDEX.replace("likelihood: low", "likelihood: often"),
        OBDEX.replace("title: {en: Lost Invented Module, de: E}", "title: {de: E}"),
        OBDEX.replace("Rough idle", "x" * 301),
        "code: P0999",
    ],
)
def test_obdex_rejects_what_the_catalogue_does_not_allow(wrong: str) -> None:
    with pytest.raises(SourceError):
        parse_obdex(wrong)


def test_a_brand_list_gives_titles_with_the_brand_written_as_in_the_models() -> None:
    codes = parse_manufacturer_file("chevy", "P1234 - Invented Sensor\n\nP1235 -   Other  one\n")
    assert [(code.code, code.brand, code.title) for code in codes] == [
        ("P1234", "Chevrolet", "Invented Sensor"),
        ("P1235", "Chevrolet", "Other one"),
    ]


def test_a_brand_list_repeating_a_code_with_the_same_title_is_fine() -> None:
    assert len(parse_manufacturer_file("ford", "P1234 - Same\nP1234 - Same\n")) == 1


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("seat", "P1234 - Unknown brand"),
        ("ford", "Not a code line"),
        ("ford", "P1234 - One\nP1234 - Another"),
        ("ford", "P4234 - Not a valid code"),
    ],
)
def test_a_brand_list_rejects_what_the_catalogue_does_not_allow(name: str, text: str) -> None:
    with pytest.raises(SourceError):
        parse_manufacturer_file(name, text)


def test_archives_give_their_commit_and_only_the_data_files() -> None:
    obdex = obdex_from_archive(
        archive({"data/generic/P0xxx.yaml": OBDEX, "data/pids/pids.yaml": "- nothing"})
    )
    assert obdex.version == COMMIT
    assert [code.code for code in obdex.codes] == ["P0999", "U0999"]


def test_brand_lists_without_a_brand_are_left_out() -> None:
    files = {
        "data/source-data/ford_codes.txt": "P1234 - Ford one",
        "data/source-data/other_codes.txt": "P1999 - No brand",
        "data/source-data/p_codes.txt": "P0300 - Generic",
    }
    codes = manufacturer_list_from_archive(archive(files)).codes
    assert [(code.code, code.brand) for code in codes] == [("P1234", "Ford")]


def test_an_archive_without_its_commit_is_rejected() -> None:
    with pytest.raises(SourceError, match="commit"):
        obdex_from_archive(archive({"data/generic/P0xxx.yaml": OBDEX}, commit="main"))


def test_each_text_is_translated_once_with_the_shortest_limit() -> None:
    codes = [*parse_obdex(OBDEX), *parse_manufacturer_file("ford", "P1234 - Rough idle")]
    texts = texts_of(codes)
    assert Text("title", "Rough idle") in texts
    assert [text.en for text in texts].count("Rough idle") == 1
    assert len(texts) == 6


def test_obdb_gives_titles_with_the_brand_of_its_repository() -> None:
    files = {"dtcs/v1/default.json": OBDB, "signalsets/v3/default.json": "{}"}
    source = obdb_from_archive(archive(files, repo="Hyundai"))
    assert source.version == COMMIT
    assert [(code.code, code.brand, code.title) for code in source.codes] == [
        ("P1999", "Hyundai", "Invented heater voltage too high"),
        ("U1999", "Hyundai", "Invented module lost"),
    ]


def codes_of(*entries: dict[str, object]) -> str:
    return json.dumps({"codes": list(entries)})


@pytest.mark.parametrize(
    ("brand", "text"),
    [
        ("Audi", json.dumps({"parent": {"repo": "Volkswagen"}, "codes": []})),
        ("Renault", OBDB),
        ("Hyundai", codes_of()),
        ("Hyundai", OBDB.replace("P1999", "P4999")),
        ("Hyundai", codes_of({"code": "P1999", "name": "One"}, {"code": "P1999", "name": "Two"})),
        ("Hyundai", codes_of({"code": "P1999"})),
        ("Hyundai", codes_of({"code": "P1999", "name": "x" * 201})),
        ("Hyundai", json.dumps({"codes": ["P1999"]})),
        ("Hyundai", "not json"),
    ],
)
def test_obdb_rejects_what_the_catalogue_does_not_allow(brand: str, text: str) -> None:
    with pytest.raises(SourceError):
        parse_obdb(brand, text)


def test_an_obdb_archive_without_its_code_list_is_rejected() -> None:
    with pytest.raises(SourceError, match=r"default\.json"):
        obdb_from_archive(archive({"signalsets/v3/default.json": "{}"}, repo="Hyundai"))


def test_from_obdb_only_the_codes_the_brand_list_lacks_are_kept() -> None:
    brand_list = parse_manufacturer_file("volkswagen", "P1102 - From the list\n")
    volkswagen = codes_of(
        {"code": "P1102", "name": "Other words"}, {"code": "P1489", "name": "New"}
    )
    peugeot = codes_of({"code": "P1102", "name": "Peugeot one"})
    obdb = [*parse_obdb("Volkswagen", volkswagen), *parse_obdb("Peugeot", peugeot)]
    kept = missing_from([*obdb, *obdb], brand_list)
    assert [(code.code, code.brand) for code in kept] == [
        ("P1489", "Volkswagen"),
        ("P1102", "Peugeot"),
    ]
