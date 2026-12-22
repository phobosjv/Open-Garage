"""Contrasenas: que se exige y como es una temporal (IDN-R005, IDN-R015)."""

from __future__ import annotations

import re
import unicodedata

import pytest

from app.contexts.identity.domain.password import (
    generate_temporary_password,
    normalize_password,
    valid_new_password,
)
from app.shared.errors import ValidationError

COMPOSED = "contraseña inventada"
DECOMPOSED = unicodedata.normalize("NFD", COMPOSED)


def _rejection(text: str, username: str = "lola", current: str | None = None) -> ValidationError:
    with pytest.raises(ValidationError) as rejected:
        valid_new_password(text, username, current)
    return rejected.value


@pytest.mark.parametrize("password", ["a" * 12, "a" * 128, "sin símbolos ni números"])
def test_password_is_accepted_by_its_length(password: str) -> None:
    assert valid_new_password(password, "lola") == password


@pytest.mark.parametrize("password", ["", "a" * 11, "a" * 129])
def test_password_out_of_length_is_rejected(password: str) -> None:
    """AC-207."""
    assert _rejection(password).details == {"fields": ["password"]}


@pytest.mark.parametrize("password", ["paco.garcia.2", "Paco.Garcia.2", "paco.garcia.2 "])
def test_username_is_rejected_as_password(password: str) -> None:
    """AC-207: sin distinguir mayusculas, igual que el propio nombre."""
    assert _rejection(password, username="Paco.Garcia.2").details == {"fields": ["password"]}


@pytest.mark.parametrize("password", [COMPOSED, DECOMPOSED])
def test_current_password_is_rejected_as_new(password: str) -> None:
    """AC-207."""
    assert _rejection(password, current=COMPOSED).details == {"fields": ["password"]}


def test_different_password_replaces_the_current_one() -> None:
    assert valid_new_password("otra frase larga", "lola", current=COMPOSED) == "otra frase larga"


def test_rejection_never_repeats_what_was_typed() -> None:
    """AC-207."""
    error = _rejection("corta-1234")

    assert "corta-1234" not in f"{error.message} {error.details}"


def test_same_password_from_two_keyboards_is_equal() -> None:
    """Una «ñ» puede llegar como un caracter o como dos, segun el teclado."""
    assert COMPOSED != DECOMPOSED
    assert normalize_password(DECOMPOSED) == normalize_password(COMPOSED)
    assert valid_new_password(DECOMPOSED, "lola") == COMPOSED


def test_length_is_measured_after_normalizing() -> None:
    """Seis «ñ» son doce caracteres en algunos teclados, y siguen siendo seis letras."""
    assert _rejection(unicodedata.normalize("NFD", "ñ" * 6)).details == {"fields": ["password"]}


def test_temporary_password_is_easy_to_copy_and_different_each_time() -> None:
    """Sin 0 ni o, y sin 1, i ni l: se dictara o se copiara de un mensaje."""
    passwords = {generate_temporary_password() for _ in range(200)}

    assert len(passwords) == 200
    readable = re.compile(r"[a-hjkmnp-z2-9]{4}(-[a-hjkmnp-z2-9]{4}){3}")
    assert all(readable.fullmatch(password) for password in passwords)


def test_temporary_password_uses_every_readable_character() -> None:
    """Un juego de caracteres recortado por error la haria mas facil de adivinar."""
    used = set("".join(generate_temporary_password() for _ in range(500))) - {"-"}

    assert used == set("abcdefghjkmnpqrstuvwxyz23456789")
