"""Ayudas para probar `identity`. Talleres, nombres y contrasenas son inventados."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

from app.contexts.identity.adapters.security import Argon2PasswordHasher
from app.contexts.identity.ports.repositories import IdentityStore, IdentityTransaction

NOW = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
PASSWORD = "una frase larga inventada"
NEW_PASSWORD = "otra frase larga inventada"
WRONG_PASSWORD = "una frase equivocada"


class FakeClock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta: float) -> None:
        self.now += timedelta(**delta)


class SpyHasher(Argon2PasswordHasher):
    """El mismo Argon2id con un coste minimo. Apunta lo que comprueba.

    `meanwhile` simula lo que ocurre en la aplicacion mientras tanto. Si escribe en la base
    de datos, falla cuando el calculo se hace dentro de una transaccion (PERS-R002).
    """

    def __init__(self) -> None:
        super().__init__(time_cost=1, memory_cost_kib=8, parallelism=1)
        self.checked: list[str] = []
        self.meanwhile: Callable[[], None] = lambda: None

    def hash(self, password: str) -> str:
        self.meanwhile()
        return super().hash(password)

    def verify(self, password_hash: str, password: str) -> bool:
        self.checked.append(password_hash)
        self.meanwhile()
        return super().verify(password_hash, password)


def yielding(transaction: IdentityTransaction) -> IdentityTransaction:
    """Al terminar deja pasar a los demas.

    Sin la pausa, leer en una transaccion y guardar en otra casi siempre sale bien, y una
    prueba no lo descubriria.
    """

    @contextmanager
    def paused() -> Iterator[IdentityStore]:
        with transaction() as store:
            yield store
        time.sleep(0.1)

    return paused


def at_once[T](times: int, action: Callable[[], T]) -> list[T]:
    barrier = threading.Barrier(times)

    def run(_: int) -> T:
        barrier.wait()
        return action()

    with ThreadPoolExecutor(times) as pool:
        return list(pool.map(run, range(times)))
