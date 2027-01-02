"""Repositorio de codigos de averia con SQLite real (TEST-R004, obd_spec.md, «Buscar»)."""

from __future__ import annotations

from dataclasses import replace

import pytest
from obd_support import NOW, a_code, add_codes, found

from app.container import Container
from app.contexts.obd.domain.query import CodeQuery
from app.contexts.obd.domain.trouble_code import (
    TroubleCode,
    TroubleCodeExistsError,
    TroubleCodeNotFoundError,
)
from app.contexts.obd.domain.values import Cause, CodeKey, Language, Likelihood, Symptom, Text
from app.contexts.obd.ports.repositories import ObdTransaction
from app.shared.pagination import Page


@pytest.fixture
def obd(container: Container) -> ObdTransaction:
    return container.obd_transaction


def test_the_whole_code_gives_that_code_only(obd: ObdTransaction) -> None:
    """AC-001."""
    add_codes(obd, a_code("P0300"), a_code("P0301"), a_code("P0302"))

    assert found(obd, "p0300") == [("P0300", None)]


def test_the_beginning_gives_the_codes_starting_so(obd: ObdTransaction) -> None:
    """AC-002."""
    add_codes(obd, a_code("P0420"), a_code("C0300"), a_code("P0301"), a_code("P0300"))

    assert found(obd, "p 030") == [("P0300", None), ("P0301", None)]


def test_words_must_all_be_in_the_title(obd: ObdTransaction) -> None:
    """AC-003: sin que cuenten las mayusculas ni las tildes."""
    add_codes(
        obd,
        a_code("P0301", title="Fallo de encendido en el cilindro 1"),
        a_code("P0130", title="Fallo del sensor de oxígeno"),
    )

    assert found(obd, "ENCENDIDO fallo") == [("P0301", None)]
    assert found(obd, "OXIGENO") == [("P0130", None)]


def test_words_are_also_searched_in_the_english_title(obd: ObdTransaction) -> None:
    """AC-004."""
    add_codes(
        obd,
        a_code("P0300", title="Fallo de encendido", title_en="Random/Multiple Cylinder Misfire"),
        a_code("P0420", title="Catalizador", title_en="Catalyst Efficiency Below Threshold"),
    )

    assert found(obd, "misfire") == [("P0300", None)]


def test_a_word_counts_as_the_beginning_of_another(obd: ObdTransaction) -> None:
    """AC-103. Solo el principio: en medio de una palabra no cuenta."""
    add_codes(obd, a_code("P0300", title="Fallo de encendido"))

    assert found(obd, "encend") == [("P0300", None)]
    assert found(obd, "cendido") == []


def test_words_are_not_searched_in_the_description(obd: ObdTransaction) -> None:
    add_codes(obd, replace(a_code("P0300", title="Fallo"), description="Se nota la bobina"))

    assert found(obd, "bobina") == []


def test_something_that_is_not_a_code_finds_nothing(obd: ObdTransaction) -> None:
    """AC-104."""
    add_codes(obd, a_code("P0300"))

    assert found(obd, "P9999") == []


def test_the_same_code_goes_generic_first_then_by_brand(obd: ObdTransaction) -> None:
    """AC-101 y AC-111: una sola vez cada uno, aunque Volkswagen valga tambien para Seat."""
    add_codes(
        obd,
        a_code("P1234", "Volkswagen"),
        a_code("P1234", "Seat"),
        a_code("P1234", "Ford"),
        a_code("P1234"),
    )

    assert found(obd, "P1234") == [
        ("P1234", None),
        ("P1234", "Ford"),
        ("P1234", "Seat"),
        ("P1234", "Volkswagen"),
    ]


def test_without_text_every_code_comes_out_page_by_page(obd: ObdTransaction) -> None:
    """AC-102."""
    codes = ["P0300", "B0001", "U0100", "C0035", "P0420"]
    add_codes(obd, *(a_code(code) for code in codes))

    pages = [found(obd, None, Page(limit=2, offset=offset)) for offset in (0, 2, 4)]

    assert [code for page in pages for code, _ in page] == sorted(codes)
    with obd() as store:
        assert store.codes.search(CodeQuery(), Page(limit=2, offset=0)).total == 5


def test_a_summary_says_which_other_brands_it_serves(obd: ObdTransaction) -> None:
    """AC-013 y AC-014."""
    add_codes(obd, a_code("P1102", "Volkswagen"), a_code("P1336", "Peugeot"), a_code("P0300"))

    with obd() as store:
        summaries = store.codes.search(CodeQuery(), Page(limit=10, offset=0)).items

    assert [summary.also_for for summary in summaries] == [
        (),
        ("Audi", "Cupra", "Seat", "Skoda"),
        ("Citroën",),
    ]


def _a_full_code() -> TroubleCode:
    return replace(
        a_code("P0300", title="Fallo de encendido", title_en="Misfire Detected"),
        description="The engine module detects misfire.\nSecond line.",
        description_en="The engine module detects misfire.\nSecond line.",
        causes=(
            Cause("Bujías gastadas", Likelihood.HIGH, "Worn spark plugs"),
            Cause("Combustible malo", None, "Bad fuel"),
        ),
        symptoms=(Symptom("Tirones", "Jerking"),),
        translated=frozenset({Text.TITLE, Text.CAUSES, Text.SYMPTOMS}),
    )


def test_a_code_comes_back_as_it_was_saved(obd: ObdTransaction) -> None:
    """AC-005: con su descripcion en ingles y sus causas en orden."""
    code = _a_full_code()
    add_codes(obd, code)

    with obd() as store:
        saved = store.codes.get(code.id)

    assert saved == code
    assert saved is not None
    assert saved.description_language is Language.ENGLISH


def test_a_corrected_code_keeps_what_was_corrected(obd: ObdTransaction) -> None:
    """AC-010 y AC-110."""
    code = _a_full_code()
    add_codes(obd, code)
    corrected = code.corrected({"title": "Fallo en varios cilindros", "causes": []}, NOW)

    with obd() as store:
        store.codes.update(corrected)
    with obd() as store:
        saved = store.codes.get(code.id)

    assert saved == corrected
    assert found(obd, "varios") == [("P0300", None)]
    assert found(obd, "misfire") == [("P0300", None)]


def test_a_code_is_found_by_its_brand_written_otherwise(obd: ObdTransaction) -> None:
    """VEH-R006."""
    seat = a_code("P1234", "Seat")
    add_codes(obd, seat, a_code("P1234"))

    with obd() as store:
        assert store.codes.find(CodeKey.of("P1234", "SEAT")) == seat
        assert store.codes.find(CodeKey.of("P1234", None)) != seat
        assert store.codes.find(CodeKey.of("P1234", "Ford")) is None


def test_the_database_rejects_the_same_code_and_brand(obd: ObdTransaction) -> None:
    """AC-106, como ultima palabra: la aplicacion lo comprueba antes."""
    add_codes(obd, a_code("P1234", "Seat"))

    with pytest.raises(TroubleCodeExistsError) as rejected:
        add_codes(obd, TroubleCode.create(code="P1234", brand="SEAT", title="Otro"))

    assert rejected.value.details == {}
    assert found(obd, "P1234") == [("P1234", "Seat")]


def test_a_deleted_code_is_gone(obd: ObdTransaction) -> None:
    """AC-011."""
    code = a_code("P0300")
    add_codes(obd, code)

    with obd() as store:
        store.codes.delete(code.id)

    with obd() as store:
        assert store.codes.get(code.id) is None
    assert found(obd, "P0300") == []


def test_what_does_not_exist_cannot_be_changed_or_deleted(obd: ObdTransaction) -> None:
    """AC-207."""
    with obd() as store, pytest.raises(TroubleCodeNotFoundError):
        store.codes.update(a_code("P0300"))
    with obd() as store, pytest.raises(TroubleCodeNotFoundError):
        store.codes.delete("no-existe")
    with obd() as store:
        assert store.codes.get("no-existe") is None
