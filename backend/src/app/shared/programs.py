"""Lo que hacen otros programas: quienes son, como se paran y como fallan (ING-R008)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

StopRequested = Callable[[], bool]


@dataclass(frozen=True)
class Engine:
    """El programa que ha sacado un texto (DATA-R004)."""

    name: str
    version: str


class ProgramFailure(StrEnum):
    TIMEOUT = "timeout"
    MEMORY = "memory"
    ERROR = "error"


class ProgramFailedError(Exception):
    """`message` es lo que ha escrito el programa: puede llevar datos del documento.

    No sale al mostrar el error, y no se registra (DATA-R002).
    """

    def __init__(self, cause: ProgramFailure, code: int | None = None, message: str = "") -> None:
        super().__init__(cause)
        self.cause = cause
        self.code = code
        self.message = message


class ProgramStoppedError(Exception):
    """Se ha cerrado a la mitad porque el worker tiene que parar (JOB-R005)."""
