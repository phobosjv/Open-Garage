"""Clientes de un taller: datos validos y privacidad (CUS-R001)."""

from __future__ import annotations

from dataclasses import fields
from datetime import UTC, datetime

import pytest

from app.contexts.customers.domain.customer import Customer, CustomerChanges
from app.shared.errors import ValidationError

NOW = datetime(2026, 12, 23, tzinfo=UTC)
# Inventado, como todos los datos de estas pruebas (TEST-R006).
PHONE = "+34600000000"
PACO = Customer.create(
    "taller-a", NOW, name="Paco, el del bar", phone=PHONE, notes="Llamar por la tarde"
)

BAD_NAME = "El nombre debe tener entre 1 y 80 caracteres, con alguna letra o número"
BAD_PHONE = "El teléfono debe tener entre 6 y 15 cifras"
BAD_NOTES = "Las notas no pueden pasar de 2000 caracteres"


def test_name_is_enough() -> None:
    """AC-001."""
    customer = Customer.create("taller-a", NOW, name="Lola")

    assert customer == Customer(
        id=customer.id,
        workshop_id="taller-a",
        name="Lola",
        phone=None,
        notes=None,
        created_at=NOW,
    )


def test_only_the_agreed_data_is_kept() -> None:
    """CUS-R001: un campo mas exige un ADR."""
    personal = {field.name for field in fields(Customer)} - {"id", "workshop_id", "created_at"}

    assert personal == {"name", "phone", "notes"}


def test_two_customers_can_have_the_same_data() -> None:
    """AC-101."""
    twin = Customer.create("taller-a", NOW, name=PACO.name, phone=PACO.phone, notes=PACO.notes)

    assert twin.id != PACO.id


def test_texts_are_tidied() -> None:
    """AC-002."""
    changed = PACO.changed({"name": "  Lola   la de  Paco ", "notes": "  Uno\n\n  dos \n"})

    assert (changed.name, changed.notes) == ("Lola la de Paco", "Uno\n\n  dos")


@pytest.mark.parametrize(
    ("written", "kept"),
    [
        ("+34 600-00.00 00", "+34600000000"),
        ("(600) 000 000", "600000000"),
        (" 600000 ", "600000"),
        ("+123456789012345", "+123456789012345"),
    ],
)
def test_phone_is_kept_without_separators(written: str, kept: str) -> None:
    """AC-002."""
    assert PACO.changed({"phone": written}).phone == kept


@pytest.mark.parametrize(
    "changes",
    [
        {"name": "a" * 80},
        {"name": "7"},
        {"name": "Юрий"},
        {"notes": "n" * 2_000},
        {"phone": None, "notes": None},
    ],
)
def test_values_at_the_limit_are_valid(changes: CustomerChanges) -> None:
    changed = PACO.changed(changes)

    assert {field: getattr(changed, field) for field in changes} == changes


@pytest.mark.parametrize(
    ("changes", "message", "field"),
    [
        ({"name": "  "}, BAD_NAME, "name"),
        ({"name": "¡...!"}, BAD_NAME, "name"),
        ({"name": "a" * 81}, BAD_NAME, "name"),
        ({"phone": ""}, BAD_PHONE, "phone"),
        ({"phone": "60000"}, BAD_PHONE, "phone"),
        ({"phone": "6" * 16}, BAD_PHONE, "phone"),
        ({"phone": "600000abc"}, BAD_PHONE, "phone"),
        ({"phone": "600+000000"}, BAD_PHONE, "phone"),
        ({"phone": "++600000000"}, BAD_PHONE, "phone"),
        ({"phone": "٦٠٠٠٠٠٠٠٠"}, BAD_PHONE, "phone"),
        ({"phone": "600000000\n600000001"}, BAD_PHONE, "phone"),
        ({"notes": "n" * 2_001}, BAD_NOTES, "notes"),
    ],
)
def test_invalid_values_are_rejected(changes: CustomerChanges, message: str, field: str) -> None:
    """AC-205. El mensaje no repite lo escrito."""
    with pytest.raises(ValidationError) as rejected:
        PACO.changed(changes)

    assert (rejected.value.message, rejected.value.details) == (message, {"fields": [field]})


def test_new_customer_is_checked_too() -> None:
    with pytest.raises(ValidationError):
        Customer.create("taller-a", NOW, name="")


@pytest.mark.parametrize("notes", ["", " \n "])
def test_blank_notes_are_no_notes(notes: str) -> None:
    assert PACO.changed({"notes": notes}).notes is None


def test_change_leaves_the_rest_as_it_was() -> None:
    """AC-003 y AC-103."""
    changed = PACO.changed({"notes": "Llamar por la mañana", "phone": None})

    assert (changed.name, changed.phone) == (PACO.name, None)
    assert changed.changed({"notes": PACO.notes, "phone": PHONE}) == PACO
    assert PACO.changed({}) == PACO


def test_private_data_is_not_shown_in_a_log() -> None:
    """AC-210."""
    shown = repr(PACO)

    assert PACO.id in shown
    assert not [text for text in ("Paco", PHONE, "Llamar") if text in shown]
