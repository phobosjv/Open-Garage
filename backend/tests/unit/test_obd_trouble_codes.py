"""Un codigo de averia: crearlo, corregirlo y las versiones del catalogo (OBD-R003 a OBD-R005)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime

import pytest

from app.contexts.obd.domain.trouble_code import (
    CodeSummary,
    TroubleCode,
    TroubleCodeExistsError,
    TroubleCodeNotFoundError,
)
from app.contexts.obd.domain.values import (
    Cause,
    CodeKey,
    Language,
    Likelihood,
    Origin,
    Symptom,
    System,
    Text,
)
from app.shared.errors import ValidationError

NOW = datetime(2027, 1, 2, 10, 0, tzinfo=UTC)
TRANSLATED = frozenset({Text.TITLE, Text.CAUSES, Text.SYMPTOMS})


def _from_catalog() -> TroubleCode:
    """Como llega de OBDex: la descripcion aun en ingles, y lo demas traducido."""
    return TroubleCode(
        id="p0300",
        code="P0300",
        title="Fallo de encendido aleatorio o en varios cilindros",
        title_en="Random/Multiple Cylinder Misfire Detected",
        description="The engine module detects misfire.",
        description_en="The engine module detects misfire.",
        causes=(Cause("Bujías gastadas", Likelihood.HIGH, "Worn spark plugs"),),
        symptoms=(Symptom("Tirones", "Jerking"),),
        origin=Origin.OBDEX,
        translated=TRANSLATED,
        catalog_version="1",
    )


def test_the_admin_adds_a_code() -> None:
    """AC-009."""
    added = TroubleCode.create(
        code="p1 234",
        brand=" Seat ",
        title="Sensor de presión del turbo: señal fuera de rango",
        causes=[Cause("Sensor averiado")],
        symptoms=[Symptom("Menos potencia")],
    )

    assert added.code == "P1234"
    assert added.brand == "Seat"
    assert added.key == CodeKey("P1234", "seat")
    assert added.origin is Origin.ADMIN
    assert not added.is_machine_translation
    assert added.edited_at is None
    assert added.catalog_version is None
    assert added.causes == (Cause("Sensor averiado"),)
    assert added.symptoms == (Symptom("Menos potencia"),)


def test_a_code_added_without_lists_or_description_has_none() -> None:
    added = TroubleCode.create(code="P0300", title="Fallo de encendido")

    assert added.brand is None
    assert added.key == CodeKey("P0300", "")
    assert added.description is None
    assert added.description_language is None
    assert added.causes == ()
    assert added.symptoms == ()


def test_the_description_of_the_admin_is_in_spanish() -> None:
    added = TroubleCode.create(code="P0300", title="Fallo", description="Se nota al arrancar")

    assert added.description_language is Language.SPANISH


def test_a_code_with_wrong_data_is_not_added() -> None:
    with pytest.raises(ValidationError) as rejected:
        TroubleCode.create(code="P4000", title="Fallo")

    assert rejected.value.details == {"fields": ["code"]}


def test_a_code_from_the_catalog_is_a_translation_with_the_description_in_english() -> None:
    """AC-005."""
    code = _from_catalog()

    assert code.is_machine_translation
    assert code.description_language is Language.ENGLISH
    assert code.system is System.POWERTRAIN
    assert code.also_for == ()


def test_correcting_the_title_keeps_the_rest_as_a_translation() -> None:
    """AC-010. El original en ingles se conserva: sigue sirviendo para buscar."""
    corrected = _from_catalog().corrected({"title": "Fallo de encendido en varios cilindros"}, NOW)

    assert corrected.title == "Fallo de encendido en varios cilindros"
    assert corrected.title_en == "Random/Multiple Cylinder Misfire Detected"
    assert corrected.edited_at == NOW
    assert corrected.edited == {Text.TITLE}
    assert corrected.translated == {Text.CAUSES, Text.SYMPTOMS}
    assert corrected.is_machine_translation


def test_sending_the_same_title_counts_as_corrected() -> None:
    """AC-107."""
    code = _from_catalog()

    corrected = code.corrected({"title": code.title}, NOW)

    assert corrected.edited == {Text.TITLE}
    assert corrected.edited_at == NOW


def test_lists_are_emptied_and_replaced_whole() -> None:
    """AC-110."""
    corrected = _from_catalog().corrected(
        {"causes": [], "symptoms": [Symptom("Vibración al ralentí")]}, NOW
    )

    assert corrected.causes == ()
    assert corrected.symptoms == (Symptom("Vibración al ralentí"),)
    assert corrected.title == _from_catalog().title


def test_none_empties_the_description_and_the_lists() -> None:
    corrected = _from_catalog().corrected(
        {"description": None, "causes": None, "symptoms": None}, NOW
    )

    assert corrected.description is None
    assert corrected.description_language is None
    assert corrected.causes == ()
    assert corrected.symptoms == ()


def test_correcting_every_translated_text_ends_the_machine_translation() -> None:
    corrected = _from_catalog().corrected(
        {"title": "Fallo", "causes": [Cause("Bujías", Likelihood.LOW)], "symptoms": []}, NOW
    )

    assert not corrected.is_machine_translation
    assert corrected.edited == TRANSLATED


def test_a_corrected_description_is_in_spanish() -> None:
    corrected = _from_catalog().corrected({"description": "El motor detecta fallos."}, NOW)

    assert corrected.description_language is Language.SPANISH
    assert corrected.description_en == "The engine module detects misfire."


def test_corrected_causes_go_from_the_most_to_the_least_likely() -> None:
    causes = [Cause("Baja", Likelihood.LOW), Cause("Alta", Likelihood.HIGH)]

    corrected = _from_catalog().corrected({"causes": causes}, NOW)

    assert [cause.text for cause in corrected.causes] == ["Alta", "Baja"]


def test_a_correction_with_wrong_data_is_rejected() -> None:
    with pytest.raises(ValidationError) as rejected:
        _from_catalog().corrected({"title": "a" * 201}, NOW)

    assert rejected.value.details == {"fields": ["title"]}


def test_nothing_to_correct_changes_nothing() -> None:
    code = _from_catalog()

    assert code.corrected({}, NOW) is code


def test_a_new_catalog_version_keeps_what_the_admin_corrected() -> None:
    """AC-108 (OBD-R005), la regla: la migracion de cada version la aplica."""
    code = _from_catalog().corrected({"title": "Título del admin"}, NOW)
    newer = replace(
        _from_catalog(),
        title="Otro título",
        description="El módulo del motor detecta el fallo.",
        translated=TRANSLATED | {Text.DESCRIPTION},
        catalog_version="2",
    )

    updated = code.updated_by(newer)

    assert updated.title == "Título del admin"
    assert updated.description == "El módulo del motor detecta el fallo."
    assert updated.description_language is Language.SPANISH
    assert updated.translated == {Text.DESCRIPTION, Text.CAUSES, Text.SYMPTOMS}
    assert updated.edited == {Text.TITLE}
    assert updated.edited_at == NOW
    assert updated.catalog_version == "2"


def test_a_new_catalog_version_does_not_touch_a_code_of_the_admin() -> None:
    code = TroubleCode.create(code="P0300", title="Fallo del admin")

    assert code.updated_by(replace(_from_catalog(), catalog_version="2")) is code


def test_a_summary_says_which_other_brands_it_serves() -> None:
    """AC-013 y AC-014."""
    volkswagen = CodeSummary(id="1", code="P1102", brand="Volkswagen", title="Sonda lambda")
    peugeot = CodeSummary(id="2", code="P1336", brand="Peugeot", title="Par motor")
    generic = CodeSummary(id="3", code="P0300", brand=None, title="Fallo de encendido")

    assert volkswagen.also_for == ("Audi", "Cupra", "Seat", "Skoda")
    assert peugeot.also_for == ("Citroën",)
    assert generic.also_for == ()


def test_a_volkswagen_code_written_otherwise_serves_its_group() -> None:
    """AC-112."""
    added = TroubleCode.create(code="P1234", brand="VOLKSWAGEN", title="Fallo")

    assert added.brand == "VOLKSWAGEN"
    assert added.also_for == ("Audi", "Cupra", "Seat", "Skoda")


def test_the_errors_say_what_happened() -> None:
    assert TroubleCodeNotFoundError().message == "No se encontró el código"
    exists = TroubleCodeExistsError("p0300")
    assert exists.message == "Ese código ya existe"
    assert exists.details == {"existing_id": "p0300"}


def test_a_duplicate_found_by_the_database_does_not_say_which() -> None:
    """La base de datos tiene la ultima palabra, pero no dice cual es el que ya estaba."""
    assert TroubleCodeExistsError().details == {}
