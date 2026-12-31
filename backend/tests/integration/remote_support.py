"""rclone de verdad haciendo de destino S3 y SFTP, en este equipo, para las pruebas del destino.

El S3 de prueba va por http: solo lo que escribe el `admin` exige https, y eso lo comprueba el
dominio.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

import pytest

from app.contexts.ops.domain.destination import (
    RemoteSettings,
    S3Settings,
    SftpSettings,
    key_fingerprint,
    key_folder,
)

needs_rclone = pytest.mark.skipif(
    shutil.which("rclone") is None, reason="Falta rclone, que trae la imagen de copias"
)
needs_ssh_keygen = pytest.mark.skipif(
    shutil.which("ssh-keygen") is None, reason="Falta ssh-keygen, para la huella del SFTP de prueba"
)

KEY = "una clave inventada para las pruebas, larga"
FOLDER = key_folder(key_fingerprint(KEY))
ACCESS_KEY = "clave-de-prueba"
SECRET = "secreto-de-prueba"
USER = "taller"
PASSWORD = "contraseña de prueba"
LOCAL = "127.0.0.1"
_READY_SECONDS = 20

# Los datos de acceso, y la carpeta del servidor de prueba donde queda lo que se le manda.
Destination = tuple[RemoteSettings, Path]


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind((LOCAL, 0))
        return int(probe.getsockname()[1])


def _wait_for(port: int, server: subprocess.Popen[bytes]) -> None:
    deadline = time.monotonic() + _READY_SECONDS
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError("El servidor de prueba no arranca")
        try:
            with socket.create_connection((LOCAL, port), timeout=1):
                return
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("El servidor de prueba no responde")


@contextmanager
def _serving(arguments: list[str], port: int, folder: Path) -> Iterator[None]:
    """rclone como servidor, en este equipo, sin leer ninguna configuracion."""
    environment = {**os.environ, "RCLONE_CONFIG": str(folder / "sin-configuracion.conf")}
    command = ["rclone", "serve", *arguments, "--addr", f"{LOCAL}:{port}", "--log-level", "ERROR"]
    with (folder / f"servidor-{port}.log").open("wb") as output:
        server = subprocess.Popen(command, env=environment, stdout=output, stderr=subprocess.STDOUT)
        try:
            _wait_for(port, server)
            yield
        finally:
            server.terminate()
            server.wait(timeout=10)


def host_key(folder: Path, name: str, kind: str = "ed25519") -> tuple[Path, str]:
    """Una clave de servidor nueva: su fichero, y su tipo y su clave, como los da ssh-keyscan."""
    path = folder / name
    subprocess.run(
        ["ssh-keygen", "-q", "-t", kind, "-N", "", "-C", "prueba", "-f", str(path)],
        check=True,
    )
    key_type, blob = path.with_name(f"{name}.pub").read_text(encoding="utf-8").split()[:2]
    return path, f"{key_type} {blob}"


@contextmanager
def serving_s3(tmp_path: Path) -> Iterator[Destination]:
    """Cada carpeta de su raiz es un bucket."""
    root = tmp_path / "s3"
    (root / "cubo").mkdir(parents=True)
    port = free_port()
    with _serving(["s3", str(root), "--auth-key", f"{ACCESS_KEY},{SECRET}"], port, tmp_path):
        settings = S3Settings(
            endpoint=f"http://{LOCAL}:{port}",
            region="",
            bucket="cubo",
            access_key_id=ACCESS_KEY,
            secret_access_key=SECRET,
        )
        yield settings, root / "cubo"


@contextmanager
def serving_sftp(tmp_path: Path, kinds: Sequence[str] = ("ed25519",)) -> Iterator[Destination]:
    """Con una clave de cada tipo de `kinds`. Lo que se pega es solo la primera."""
    root = tmp_path / "sftp"
    root.mkdir()
    keys = [host_key(tmp_path, f"llave-{kind}", kind) for kind in kinds]
    public = keys[0][1]
    port = free_port()
    arguments = ["sftp", str(root), "--user", USER, "--pass", PASSWORD]
    for key, _public in keys:
        arguments += ["--key", str(key)]
    with _serving(arguments, port, tmp_path):
        settings = SftpSettings(
            host=LOCAL,
            port=port,
            user=USER,
            password=PASSWORD,
            folder="copias",
            host_key=f"[{LOCAL}]:{port} {public}",
        )
        yield settings, root / "copias"
