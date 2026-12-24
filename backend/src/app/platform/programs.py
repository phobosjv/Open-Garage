"""Ejecuta un programa que abre ficheros ajenos, sin fiarse de lo que lleven (ADR-0019).

Va en un proceso aparte: si agota la memoria o el tiempo, cae el y no el worker (ING-R008).
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager, suppress
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

from app.shared.errors import StorageFullError
from app.shared.programs import (
    ProgramFailedError,
    ProgramFailure,
    ProgramStoppedError,
    StopRequested,
)

# Sin sitio, un programa puede dejar el texto a medias sin decirlo.
_MIN_FREE_BYTES = 2 * 1024**3
_MAX_OUTPUT_BYTES = 64 * 1024**2
_MAX_MESSAGE_BYTES = 2_000
_POLL_SECONDS = 0.2

# El primero que cierra el sistema si falta memoria, y sin poder escribir ficheros de mas de 1 GB.
# `ulimit` cuenta en bloques de 512 bytes.
_LAUNCHER = 'echo 1000 > /proc/self/oom_score_adj; ulimit -f 2097152; exec "$@"'
# Lo que responde `sh` si no lo encuentra o no lo puede ejecutar.
_NOT_INSTALLED = (126, 127)
_KILLED = 9


class ProgramNotInstalledError(Exception):
    """No es culpa del documento: cuando se instale, saldra bien."""


class Output(NamedTuple):
    text: bytes
    messages: bytes


@contextmanager
def temporary_folder() -> Iterator[Path]:
    """Vacia, y con un nombre que no dice nada del documento. Se borra al terminar."""
    with TemporaryDirectory(prefix="taller-", ignore_cleanup_errors=True) as name:
        folder = Path(name)
        if shutil.disk_usage(folder).free < _MIN_FREE_BYTES:
            raise StorageFullError
        yield folder


def run_program(command: Sequence[str], seconds: int, stop_requested: StopRequested) -> Output:
    """Lo que ha escrito. Lanza ProgramFailedError si no termina bien, y no deja procesos."""
    with temporary_folder() as folder:
        text, messages = folder / "text", folder / "messages"
        with text.open("wb") as stdout, messages.open("wb") as stderr:
            # Las ordenes son fijas: solo cambian las rutas, y las pone la aplicacion.
            process = subprocess.Popen(  # noqa: S603
                ["/bin/sh", "-c", _LAUNCHER, "sh", *command],
                cwd=folder,
                env=_environment(folder),
                stdin=subprocess.DEVNULL,
                stdout=stdout,
                stderr=stderr,
                start_new_session=True,
            )
            try:
                code = _wait(process, seconds, stop_requested)
            finally:
                _kill_all(process)
        _ensure_success(code, messages)
        return Output(_head(text, _MAX_OUTPUT_BYTES), _head(messages, _MAX_MESSAGE_BYTES))


def _environment(folder: Path) -> dict[str, str]:
    """Nada de lo que hay en `.env` (SEC-R015)."""
    return {
        "PATH": os.environ.get("PATH", os.defpath),
        "HOME": str(folder),
        "TMPDIR": str(folder),
        "LANG": "C.UTF-8",
        # Con mas procesadores termina casi a la vez, y la aplicacion responde peor.
        "OMP_THREAD_LIMIT": "1",
    }


def _wait(process: subprocess.Popen[bytes], seconds: int, stop_requested: StopRequested) -> int:
    deadline = time.monotonic() + seconds
    while True:
        try:
            return process.wait(_POLL_SECONDS)
        except subprocess.TimeoutExpired:
            if stop_requested():
                raise ProgramStoppedError from None
            if time.monotonic() >= deadline:
                raise ProgramFailedError(ProgramFailure.TIMEOUT) from None


def _kill_all(process: subprocess.Popen[bytes]) -> None:
    """Tambien lo que haya lanzado. Windows no tiene grupos, y alli solo se desarrolla."""
    if sys.platform == "win32":
        process.kill()
    else:
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
    process.wait()


def _ensure_success(code: int, messages: Path) -> None:
    if code == 0:
        return
    if code in _NOT_INSTALLED:
        raise ProgramNotInstalledError
    # Nadie mas lo cierra asi. Si cayo un proceso suyo, `sh` responde 128 mas la senal.
    was_killed = code in (-_KILLED, 128 + _KILLED)
    cause = ProgramFailure.MEMORY if was_killed else ProgramFailure.ERROR
    message = _head(messages, _MAX_MESSAGE_BYTES).decode("utf-8", "replace")
    raise ProgramFailedError(cause, code, message)


def _head(file: Path, size: int) -> bytes:
    with file.open("rb") as content:
        return content.read(size)
