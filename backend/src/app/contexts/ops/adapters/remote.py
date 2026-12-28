"""El destino con rclone: S3 o SFTP, y encima un `crypt` (ops_contracts.md, «El destino con
rclone»).

rclone trabaja en `secretos/rclone/`, solo de su dueno: alli estan la huella del servidor SFTP y
lo que rclone guarde. Se vacia antes y despues de cada vez: `copias` hace un encargo cada vez
(OPS-R010). Lo que dice rclone no se guarda ni se registra: solo su motivo (OPS-R012).
"""

from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from pydantic import SecretStr

from app.contexts.ops.adapters.rclone import (
    PROGRAM,
    QUIET,
    environment,
    obscured,
    remote_variables,
)
from app.contexts.ops.domain.backup import BackupFailedError, FailureReason
from app.contexts.ops.domain.destination import RemoteSettings, S3Settings, SftpSettings

WORKSPACE_NAME = "rclone"
# De mas de una letra: en Windows, `d:` es una unidad.
_BASE = "destino"
_CRYPT = "cifrado"
_KNOWN_HOSTS = "known_hosts"
_TEST_BYTES = 1024
# Si no llega, que se sepa pronto. Una vuelta mas, por si el fallo es pasajero.
_PATIENCE = ("--contimeout", "15s", "--timeout", "60s", "--low-level-retries", "2")
_RUN_SECONDS = 300
_PRIVATE_FOLDER = 0o700
# Lo que dice el destino, en minusculas, y su motivo. Manda el primero que aparezca.
_SIGNS: Sequence[tuple[FailureReason, Sequence[str]]] = (
    (FailureReason.REMOTE_HOST_CHANGED, ("knownhosts:",)),
    (
        FailureReason.REMOTE_UNAUTHORIZED,
        (
            "unable to authenticate",
            "invalidaccesskeyid",
            "signaturedoesnotmatch",
            "accessdenied",
            "statuscode: 401",
            "statuscode: 403",
        ),
    ),
    (FailureReason.REMOTE_NOT_FOUND, ("nosuchbucket", "statuscode: 404", "permission denied")),
    (
        FailureReason.REMOTE_FULL,
        ("quotaexceeded", "quota exceeded", "no space left", "insufficient storage"),
    ),
    (
        FailureReason.REMOTE_UNREACHABLE,
        ("dial tcp", "no such host", "i/o timeout", "connection reset", "tls:", "x509:"),
    ),
)


class RcloneRemoteMirror:
    def __init__(self, secrets: Path, key: SecretStr | None, program: str = PROGRAM) -> None:
        self._workspace_path = secrets / WORKSPACE_NAME
        self._key = key
        self._program = program

    def try_out(self, settings: RemoteSettings, folder: str) -> None:
        """Lo de prueba es aleatorio y va cifrado, como todo lo demas: tambien su nombre."""
        name = f"{_CRYPT}:prueba-{uuid4().hex}"
        content = os.urandom(_TEST_BYTES)
        with self._workspace() as home:
            variables = self._variables(settings, folder, home)
            self._run(["rcat", name], variables, content)
            if self._run(["cat", name], variables) != content:
                raise RuntimeError("El destino no devuelve lo que se le ha dado")
            self._run(["deletefile", name], variables)

    @contextmanager
    def _workspace(self) -> Iterator[Path]:
        home = self._workspace_path
        shutil.rmtree(home, ignore_errors=True)
        home.mkdir(mode=_PRIVATE_FOLDER, parents=True)
        try:
            yield home
        finally:
            shutil.rmtree(home, ignore_errors=True)

    def _variables(self, settings: RemoteSettings, folder: str, home: Path) -> dict[str, str]:
        key = None if self._key is None else self._key.get_secret_value()
        if not key:
            raise BackupFailedError(FailureReason.NO_KEY)
        crypt = {
            "type": "crypt",
            # Con la barra final, rclone no mira antes si la carpeta es un fichero. Si no llegaba
            # al S3, lo daba por fichero y el motivo de verdad se perdia.
            "remote": f"{_BASE}:{_joined(settings.place.path, folder)}/",
            "filename_encryption": "standard",
            "directory_name_encryption": "true",
            "password": obscured(self._program, key, home),
        }
        base = self._base(settings, home)
        return environment(
            home, {**remote_variables(_BASE, base), **remote_variables(_CRYPT, crypt)}
        )

    def _base(self, settings: RemoteSettings, home: Path) -> dict[str, str]:
        if isinstance(settings, S3Settings):
            return _s3(settings)
        return self._sftp(settings, home)

    def _sftp(self, settings: SftpSettings, home: Path) -> dict[str, str]:
        """Sin ordenes en el servidor, y si la huella no es la guardada, para antes de entrar."""
        known_hosts = home / _KNOWN_HOSTS
        known_hosts.write_text(f"{settings.host_key}\n", encoding="utf-8")
        return {
            "type": "sftp",
            "host": settings.host,
            "port": str(settings.port),
            "user": settings.user,
            "pass": obscured(self._program, settings.password, home),
            "shell_type": "none",
            "known_hosts_file": str(known_hosts),
        }

    def _run(self, command: list[str], variables: dict[str, str], given: bytes = b"") -> bytes:
        """Las ordenes son fijas, y los datos de acceso van en el entorno."""
        try:
            result = subprocess.run(  # noqa: S603
                [self._program, *command, *QUIET, *_PATIENCE],
                input=given,
                env=variables,
                capture_output=True,
                timeout=_RUN_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise BackupFailedError(FailureReason.REMOTE_UNREACHABLE) from None
        if result.returncode != 0:
            raise _failure(result.returncode, result.stderr)
        return result.stdout


def _s3(settings: S3Settings) -> dict[str, str]:
    """La aplicacion no crea buckets: una clave limitada a su bucket no podria."""
    values = {
        "type": "s3",
        "provider": "Other",
        "endpoint": settings.endpoint,
        "access_key_id": settings.access_key_id,
        "secret_access_key": settings.secret_access_key,
        "no_check_bucket": "true",
    }
    if settings.region:
        values["region"] = settings.region
    return values


def _joined(*parts: str) -> str:
    return "/".join(part for part in parts if part)


def reason_of(messages: bytes) -> FailureReason | None:
    """El motivo de lo que dice el destino, o nada si no se conoce."""
    text = messages.decode(errors="replace").lower()
    return next((reason for reason, signs in _SIGNS if any(sign in text for sign in signs)), None)


def _failure(code: int, messages: bytes) -> Exception:
    """Sin su texto: podria llevar algo que no debe ir al registro (OPS-R012)."""
    reason = reason_of(messages)
    if reason is None:
        return RuntimeError(f"rclone ha terminado con el codigo {code}")
    return BackupFailedError(reason)
