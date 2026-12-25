"""Argon2id y huellas (SEC-R001, IDN-R011, IDN-R016)."""

from __future__ import annotations

import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Lock

import argon2
import pytest
from argon2.exceptions import InvalidHashError

from app.contexts.identity.adapters.security import Argon2PasswordHasher, hmac_fingerprint

PASSWORD = "una frase larga inventada"
KEY = "clave-de-pruebas-suficientemente-larga-000000"


@pytest.fixture
def cheap() -> Argon2PasswordHasher:
    return Argon2PasswordHasher(time_cost=1, memory_cost_kib=8, parallelism=1)


def test_default_cost_is_the_agreed_one() -> None:
    """Los valores de la spec: 64 MiB, 3 pasadas y 4 hilos."""
    assert Argon2PasswordHasher().hash(PASSWORD).startswith("$argon2id$v=19$m=65536,t=3,p=4$")


def test_only_the_right_password_is_recognised(cheap: Argon2PasswordHasher) -> None:
    password_hash = cheap.hash(PASSWORD)

    assert cheap.verify(password_hash, PASSWORD)
    assert not cheap.verify(password_hash, PASSWORD + " ")


def test_equal_passwords_have_different_hashes(cheap: Argon2PasswordHasher) -> None:
    assert cheap.hash(PASSWORD) != cheap.hash(PASSWORD)


def test_hash_with_another_cost_has_to_be_updated(cheap: Argon2PasswordHasher) -> None:
    password_hash = cheap.hash(PASSWORD)

    assert not cheap.needs_rehash(password_hash)
    assert Argon2PasswordHasher().needs_rehash(password_hash)


def test_damaged_hash_is_not_taken_for_a_wrong_password(cheap: Argon2PasswordHasher) -> None:
    with pytest.raises(InvalidHashError):
        cheap.verify("dato-estropeado", PASSWORD)


class CountingArgon2:
    """En vez de calcular, apunta cuantas hay a la vez."""

    def __init__(self, *_: int) -> None:
        self.most = self._now = 0
        self._lock = Lock()

    def hash(self, password: str) -> str:
        with self._counted():
            return password

    def verify(self, password_hash: str, password: str) -> bool:
        with self._counted():
            return password_hash == password

    @contextmanager
    def _counted(self) -> Iterator[None]:
        with self._lock:
            self._now += 1
            self.most = max(self.most, self._now)
        time.sleep(0.02)
        yield
        with self._lock:
            self._now -= 1


def test_only_two_passwords_are_worked_on_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """AC-113: las demas esperan su turno, y todas reciben su respuesta."""
    argon = CountingArgon2()
    monkeypatch.setattr(argon2, "PasswordHasher", lambda *_: argon)
    hasher = Argon2PasswordHasher()

    with ThreadPoolExecutor(10) as people:
        checks = [people.submit(hasher.verify, PASSWORD, PASSWORD) for _ in range(5)]
        changes = [people.submit(hasher.hash, PASSWORD) for _ in range(5)]

    assert all(check.result() for check in checks)
    assert [change.result() for change in changes] == [PASSWORD] * 5
    assert argon.most == 2


def test_fingerprint_depends_on_the_text_and_on_the_key() -> None:
    fingerprint = hmac_fingerprint(KEY)

    assert fingerprint("paco") == fingerprint("paco")
    assert fingerprint("paco") != fingerprint("marta")
    assert fingerprint("paco") != hmac_fingerprint(KEY + "1")("paco")


def test_fingerprint_is_the_agreed_one() -> None:
    """HMAC-SHA-256, calculado aparte con OpenSSL. Si cambiara, se cerrarian las sesiones."""
    expected = "dad9ea68b35b701221415815a79ac1ce8b27d9a4130eb0244752c8782893bf79"

    assert hmac_fingerprint(KEY)("paco") == expected
