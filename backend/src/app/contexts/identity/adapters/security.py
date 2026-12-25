"""Argon2id para las contrasenas y HMAC para las huellas."""

from __future__ import annotations

import hashlib
import hmac
from threading import Semaphore

import argon2
from argon2.exceptions import VerifyMismatchError

from app.contexts.identity.ports.security import Fingerprint

# RFC 9106, para equipos con poca memoria. Van escritos aqui, y no por defecto, para que
# actualizar la libreria no los cambie sin que nadie lo decida.
TIME_COST = 3
MEMORY_COST_KIB = 64 * 1024
PARALLELISM = 4

# Cada una ocupa MEMORY_COST_KIB mientras dura. Sin un tope, unos pocos accesos a la vez, aunque
# fueran con nombres inventados, dejaban a la API sin memoria (IDN-R016).
MAX_AT_ONCE = 2


class Argon2PasswordHasher:
    def __init__(
        self,
        time_cost: int = TIME_COST,
        memory_cost_kib: int = MEMORY_COST_KIB,
        parallelism: int = PARALLELISM,
    ) -> None:
        self._argon2 = argon2.PasswordHasher(time_cost, memory_cost_kib, parallelism)
        self._turns = Semaphore(MAX_AT_ONCE)

    def hash(self, password: str) -> str:
        with self._turns:
            return self._argon2.hash(password)

    def verify(self, password_hash: str, password: str) -> bool:
        # Solo este error significa «contrasena incorrecta». Con un hash danado hay que
        # enterarse, no decirle a su titular que se ha equivocado.
        try:
            with self._turns:
                return self._argon2.verify(password_hash, password)
        except VerifyMismatchError:
            return False

    def needs_rehash(self, password_hash: str) -> bool:
        return self._argon2.check_needs_rehash(password_hash)


def hmac_fingerprint(secret_key: str) -> Fingerprint:
    key = secret_key.encode()

    def fingerprint(text: str) -> str:
        return hmac.new(key, text.encode(), hashlib.sha256).hexdigest()

    return fingerprint
