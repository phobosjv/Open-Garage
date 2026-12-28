"""El destino con rclone de verdad, que aqui hace tambien de servidor S3 y SFTP (TEST-R005).

AC-009, AC-211, AC-215, AC-302 y OPS-R012. Los dos tipos pasan las mismas pruebas. El S3 de
prueba va por http: solo lo que escribe el `admin` exige https, y eso lo comprueba el dominio.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr

from app.contexts.ops.adapters import remote as remote_adapter
from app.contexts.ops.adapters.remote import WORKSPACE_NAME, RcloneRemoteMirror, reason_of
from app.contexts.ops.domain.backup import BackupFailedError, FailureReason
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

Destination = tuple[RemoteSettings, Path]


def _free_port() -> int:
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


def _host_key(folder: Path, name: str) -> tuple[Path, str]:
    """Una clave de servidor nueva: su fichero, y su tipo y su clave, como los da ssh-keyscan."""
    path = folder / name
    subprocess.run(
        ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "prueba", "-f", str(path)],
        check=True,
    )
    key_type, blob = path.with_name(f"{name}.pub").read_text(encoding="utf-8").split()[:2]
    return path, f"{key_type} {blob}"


@pytest.fixture
def s3(tmp_path: Path) -> Iterator[Destination]:
    """Cada carpeta de su raiz es un bucket."""
    root = tmp_path / "s3"
    (root / "cubo").mkdir(parents=True)
    port = _free_port()
    with _serving(["s3", str(root), "--auth-key", f"{ACCESS_KEY},{SECRET}"], port, tmp_path):
        settings = S3Settings(
            endpoint=f"http://{LOCAL}:{port}",
            region="",
            bucket="cubo",
            access_key_id=ACCESS_KEY,
            secret_access_key=SECRET,
        )
        yield settings, root / "cubo"


@pytest.fixture
def sftp(tmp_path: Path) -> Iterator[Destination]:
    root = tmp_path / "sftp"
    root.mkdir()
    key, public = _host_key(tmp_path, "llave")
    port = _free_port()
    arguments = ["sftp", str(root), "--user", USER, "--pass", PASSWORD, "--key", str(key)]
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


@pytest.fixture(params=["s3", pytest.param("sftp", marks=needs_ssh_keygen)])
def destination(request: pytest.FixtureRequest) -> Destination:
    found: Destination = request.getfixturevalue(request.param)
    return found


@pytest.fixture
def secrets(tmp_path: Path) -> Path:
    return tmp_path / "secretos"


@pytest.fixture
def mirror(secrets: Path) -> RcloneRemoteMirror:
    return RcloneRemoteMirror(secrets, SecretStr(KEY))


def _failed(mirror: RcloneRemoteMirror, settings: RemoteSettings) -> FailureReason:
    with pytest.raises(BackupFailedError) as caught:
        mirror.try_out(settings, FOLDER)
    return caught.value.reason


def _watching(monkeypatch: pytest.MonkeyPatch, place: Path) -> list[list[Path]]:
    """Lo que hay en el destino despues de cada orden de rclone que lo toca."""
    seen: list[list[Path]] = []
    real = subprocess.run

    def run(args: list[str], **options: Any) -> Any:
        result = real(args, **options)
        if args[1] != "obscure":
            files = sorted(path.relative_to(place) for path in place.rglob("*") if path.is_file())
            seen.append(files)
        return result

    monkeypatch.setattr(remote_adapter.subprocess, "run", run)
    return seen


pytestmark = needs_rclone


def test_it_writes_reads_and_deletes_a_test_file_in_its_folder(
    destination: Destination,
    mirror: RcloneRemoteMirror,
    secrets: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AC-009 y OPS-R015: cifrado, tambien su nombre. No deja nada, ni alli ni en secretos/."""
    settings, place = destination
    seen = _watching(monkeypatch, place)

    mirror.try_out(settings, FOLDER)

    written, read, deleted = seen
    assert len(written) == 1
    assert written[0].parent.as_posix() == FOLDER
    assert "prueba" not in written[0].name
    assert read == written
    assert deleted == []
    assert not (secrets / WORKSPACE_NAME).exists()


def test_access_data_reach_rclone_only_in_its_environment(
    destination: Destination, mirror: RcloneRemoteMirror, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-302 y SEC-R015: nunca en la linea de ordenes. La clave y la contrasena, ofuscadas, y
    nada de `.env`."""
    settings, _place = destination
    monkeypatch.setenv("BACKUP_ENCRYPTION_KEY", KEY)
    monkeypatch.setenv("SECRET_KEY", "otra clave inventada del servidor")
    calls: list[dict[str, Any]] = []
    real = subprocess.run

    def run(args: list[str], **options: Any) -> Any:
        calls.append({"args": args, "env": options["env"], "input": options["input"]})
        return real(args, **options)

    monkeypatch.setattr(remote_adapter.subprocess, "run", run)
    mirror.try_out(settings, FOLDER)

    assert [call["args"][1] for call in calls if call["args"][1] != "obscure"] == [
        "rcat",
        "cat",
        "deletefile",
    ]
    for call in calls:
        assert not [arg for arg in call["args"] if any(s in arg for s in (KEY, SECRET, PASSWORD))]
        assert not {"BACKUP_ENCRYPTION_KEY", "SECRET_KEY"} & set(call["env"])
        assert not {KEY, PASSWORD} & set(call["env"].values())
    obscured = [call["input"] for call in calls if call["args"][1] == "obscure"]
    assert KEY.encode() in obscured
    variables = calls[-1]["env"]
    assert variables["RCLONE_CONFIG_CIFRADO_FILENAME_ENCRYPTION"] == "standard"
    assert variables["RCLONE_CONFIG_CIFRADO_DIRECTORY_NAME_ENCRYPTION"] == "true"
    if isinstance(settings, SftpSettings):
        assert PASSWORD.encode() in obscured
        assert variables["RCLONE_CONFIG_DESTINO_SHELL_TYPE"] == "none"
    else:
        assert variables["RCLONE_CONFIG_DESTINO_NO_CHECK_BUCKET"] == "true"


def test_access_data_the_destination_does_not_take(
    destination: Destination, mirror: RcloneRemoteMirror, secrets: Path
) -> None:
    """AC-211 y AC-212. secretos/rclone tambien se vacia."""
    settings, _place = destination
    if isinstance(settings, S3Settings):
        wrong: RemoteSettings = replace(settings, secret_access_key="otro-secreto-de-prueba")
    else:
        wrong = replace(settings, password="otra contraseña de prueba")

    assert _failed(mirror, wrong) is FailureReason.REMOTE_UNAUTHORIZED
    assert not (secrets / WORKSPACE_NAME).exists()


def test_a_bucket_that_is_not_there(s3: Destination, mirror: RcloneRemoteMirror) -> None:
    """AC-211: la aplicacion no crea buckets."""
    settings, _place = s3
    assert isinstance(settings, S3Settings)

    assert _failed(mirror, replace(settings, bucket="no-esta")) is FailureReason.REMOTE_NOT_FOUND


@needs_ssh_keygen
def test_another_host_key_stops_before_going_in(
    sftp: Destination, mirror: RcloneRemoteMirror, tmp_path: Path
) -> None:
    """AC-215: con otra huella no se llega a entrar, asi que la contrasena no sale."""
    settings, place = sftp
    assert isinstance(settings, SftpSettings)
    _key, other = _host_key(tmp_path, "otra")
    changed = replace(settings, host_key=f"[{LOCAL}]:{settings.port} {other}")

    assert _failed(mirror, changed) is FailureReason.REMOTE_HOST_CHANGED
    assert not place.exists()


def test_a_server_that_does_not_answer(
    destination: Destination, mirror: RcloneRemoteMirror
) -> None:
    settings, _place = destination
    port = _free_port()
    if isinstance(settings, S3Settings):
        silent: RemoteSettings = replace(settings, endpoint=f"http://{LOCAL}:{port}")
    else:
        silent = replace(settings, port=port)

    assert _failed(mirror, silent) is FailureReason.REMOTE_UNREACHABLE


def test_without_the_key_nothing_is_tried(secrets: Path) -> None:
    """OPS-R005: lo que sale del servidor va cifrado."""
    settings = S3Settings(
        endpoint="https://s3.example.com",
        region="",
        bucket="cubo",
        access_key_id=ACCESS_KEY,
        secret_access_key=SECRET,
    )

    assert _failed(RcloneRemoteMirror(secrets, None), settings) is FailureReason.NO_KEY


@pytest.mark.parametrize(
    ("said", "reason"),
    [
        (b"handshake failed: knownhosts: key mismatch", FailureReason.REMOTE_HOST_CHANGED),
        (b"handshake failed: knownhosts: key is unknown", FailureReason.REMOTE_HOST_CHANGED),
        (b"ssh: unable to authenticate, attempted methods", FailureReason.REMOTE_UNAUTHORIZED),
        (b"StatusCode: 403, api error InvalidAccessKeyId", FailureReason.REMOTE_UNAUTHORIZED),
        (b"api error SignatureDoesNotMatch: The request", FailureReason.REMOTE_UNAUTHORIZED),
        (b"StatusCode: 403, api error AccessDenied", FailureReason.REMOTE_UNAUTHORIZED),
        (b"StatusCode: 404, api error NoSuchBucket", FailureReason.REMOTE_NOT_FOUND),
        (b'sftp: "permission denied" (SSH_FX_PERMISSION_DENIED)', FailureReason.REMOTE_NOT_FOUND),
        (b"api error QuotaExceeded", FailureReason.REMOTE_FULL),
        (b"write: no space left on device", FailureReason.REMOTE_FULL),
        (b"dial tcp 127.0.0.1:9: connectex: denegada", FailureReason.REMOTE_UNREACHABLE),
        (b"dial tcp: lookup no-existe.invalid: no such host", FailureReason.REMOTE_UNREACHABLE),
        (b"tls: failed to verify certificate: x509", FailureReason.REMOTE_UNREACHABLE),
        (b"algo que no se conoce", None),
    ],
)
def test_what_the_destination_says_becomes_a_reason(said: bytes, reason: FailureReason) -> None:
    """OPS-R012: su texto no se guarda. Lo que no se conoce es un error inesperado."""
    assert reason_of(said) is reason
