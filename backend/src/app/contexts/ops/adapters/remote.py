"""El destino con rclone: S3 o SFTP, y encima un `crypt` (ops_contracts.md, «El destino con
rclone»).

rclone trabaja en `secretos/rclone/`, solo de su dueno: alli estan la huella del servidor SFTP y
lo que rclone guarde. Se vacia antes y despues de cada vez: `copias` hace un encargo cada vez
(OPS-R010). Lo que dice rclone no se guarda ni se registra: solo su motivo (OPS-R012).

Alli, las mismas carpetas que en el servidor: `copias/<id>/` y `ficheros/ab/cd/<sha256>`.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from collections.abc import Collection, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from pydantic import SecretStr

from app.contexts.ops.adapters.backup_folder import (
    CONTENTS_DIR,
    COPIES_DIR,
    DATABASE_NAME,
    MANIFEST_NAME,
    UNFINISHED_DIR,
    manifest_from_json,
    target_errors,
)
from app.contexts.ops.adapters.rclone import (
    PROGRAM,
    QUIET,
    environment,
    host_key_algorithms,
    obscured,
    remote_variables,
)
from app.contexts.ops.domain.backup import (
    Backup,
    BackupFailedError,
    BackupOrigin,
    FailureReason,
    Manifest,
    NotABackupIdError,
    id_suffix,
)
from app.contexts.ops.domain.destination import RemoteSettings, S3Settings, SftpSettings
from app.contexts.ops.ports.backups import PendingBackup

WORKSPACE_NAME = "rclone"
# De mas de una letra: en Windows, `d:` es una unidad.
_BASE = "destino"
_CRYPT = "cifrado"
_KNOWN_HOSTS = "known_hosts"
_TEST_BYTES = 1024
# Si no llega, que se sepa pronto. Una vuelta mas, por si el fallo es pasajero.
_PATIENCE = ("--contimeout", "15s", "--timeout", "60s", "--low-level-retries", "2")
_RUN_SECONDS = 300
# La primera subida puede ser grande. Si la conexion se queda parada, rclone se rinde antes.
_UPLOAD_SECONDS = 12 * 60 * 60
_PRIVATE_FOLDER = 0o700
_DELETING = "borrar.txt"
_FETCHING = "traer.txt"
_CONTENT = re.compile(r"[0-9a-f]{64}")
# Una traida no se vuelve a subir: sus datos ya estan alli, con el nombre que tenian.
_NOT_FETCHED = ("--filter", f"- /{COPIES_DIR}/*-{id_suffix(BackupOrigin.FROM_DRIVE)}/**")
# Primero los contenidos, luego cada base.db y al final cada lista: una copia alli esta entera
# cuando tiene su lista. Cada paso, desde la carpeta de las copias a la raiz del `crypt`, que
# lleva la barra final: una subcarpeta cifrada la pierde, y el motivo de un fallo con ella.
_UPLOAD_STEPS: Sequence[Sequence[str]] = (
    ("--include", f"/{CONTENTS_DIR}/**"),
    (
        *_NOT_FETCHED,
        *("--filter", f"- /{COPIES_DIR}/*/{MANIFEST_NAME}"),
        *("--filter", f"+ /{COPIES_DIR}/**"),
        *("--filter", "- **"),
    ),
    (
        *_NOT_FETCHED,
        *("--filter", f"+ /{COPIES_DIR}/*/{MANIFEST_NAME}"),
        *("--filter", "- **"),
    ),
)
# Lo que dice el destino, en minusculas, y su motivo. Manda el primero que aparezca.
_SIGNS: Sequence[tuple[FailureReason, Sequence[str]]] = (
    # El servidor no tiene ninguna clave del tipo de las de la huella: tampoco es el guardado.
    (FailureReason.REMOTE_HOST_CHANGED, ("knownhosts:", "no common algorithm for host key")),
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


class _Rclone:
    """Lo comun: su carpeta de trabajo, su configuracion en el entorno y como se le llama."""

    def __init__(self, secrets: Path, key: SecretStr | None, program: str = PROGRAM) -> None:
        self._workspace_path = secrets / WORKSPACE_NAME
        self._key = key
        self._program = program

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
            "host_key_algorithms": host_key_algorithms(settings.host_key),
        }

    def _run(
        self,
        command: list[str],
        variables: dict[str, str],
        given: bytes = b"",
        *,
        seconds: int = _RUN_SECONDS,
        missing_ok: bool = False,
    ) -> bytes:
        """Las ordenes son fijas, y los datos de acceso van en el entorno."""
        try:
            result = subprocess.run(  # noqa: S603
                [self._program, *command, *QUIET, *_PATIENCE],
                input=given,
                env=variables,
                capture_output=True,
                timeout=seconds,
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise BackupFailedError(FailureReason.REMOTE_UNREACHABLE) from None
        if result.returncode == 0:
            return result.stdout
        if missing_ok and b"directory not found" in result.stderr.lower():
            return b""
        raise _failure(result.returncode, result.stderr)


class RcloneRemoteMirror(_Rclone):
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


class RcloneRemoteBackups(_Rclone):
    def __init__(
        self, secrets: Path, key: SecretStr | None, backups: Path, program: str = PROGRAM
    ) -> None:
        """`backups`, la carpeta de las copias en el servidor (BACKUP_TARGET_PATH)."""
        super().__init__(secrets, key, program)
        self._backups = backups

    def upload(self, settings: RemoteSettings, folder: str) -> None:
        """Solo `copias/` y `ficheros/`. Lo que ya esta no se vuelve a enviar: una copia, o un
        contenido, no cambian."""
        command = ["copy", str(self._backups), f"{_CRYPT}:", "--ignore-existing"]
        with self._workspace() as home:
            variables = self._variables(settings, folder, home)
            for chosen in _UPLOAD_STEPS:
                self._run([*command, *chosen], variables, seconds=_UPLOAD_SECONDS)

    def delete(self, settings: RemoteSettings, folder: str, names: Collection[str]) -> None:
        """Con la lista de lo que se borra, nunca igualando las carpetas (OPS-R006)."""
        paths = _remote_paths(names)
        if not paths:
            return
        with self._workspace() as home:
            variables = self._variables(settings, folder, home)
            listing = home / _DELETING
            listing.write_text("".join(f"{path}\n" for path in paths), encoding="utf-8")
            command = ["delete", f"{_CRYPT}:", "--files-from-raw", str(listing)]
            self._run(command, variables, seconds=_UPLOAD_SECONDS)
            copies = any(path.startswith(f"{COPIES_DIR}/") for path in paths)
            if copies and isinstance(settings, SftpSettings):
                # Alli queda vacia la carpeta de cada copia borrada. En S3 no hay carpetas.
                command = ["rmdirs", f"{_CRYPT}:{COPIES_DIR}", "--leave-root"]
                self._run(command, variables, seconds=_UPLOAD_SECONDS, missing_ok=True)

    def list_backups(self, settings: RemoteSettings, folder: str) -> Sequence[str]:
        """Desde la raiz del `crypt`, como al subir. rclone no entra en `ficheros/`."""
        chosen = ("--include", f"/{COPIES_DIR}/*/{MANIFEST_NAME}")
        command = ["lsf", f"{_CRYPT}:", "-R", "--files-only", *chosen]
        with self._workspace() as home:
            listed = self._run(command, self._variables(settings, folder, home), missing_ok=True)
        return sorted(_listed_backups(listed), reverse=True)

    def manifest(self, settings: RemoteSettings, folder: str, backup_id: str) -> Manifest:
        """Desde la raiz del `crypt` y con filtro, como al listar. Si no esta, rclone no da nada:
        en S3 termina bien, y en SFTP, sin la carpeta."""
        Backup.from_id(backup_id)
        chosen = ("--include", f"/{COPIES_DIR}/{backup_id}/{MANIFEST_NAME}")
        with self._workspace() as home:
            variables = self._variables(settings, folder, home)
            listing = self._run(["cat", f"{_CRYPT}:", *chosen], variables, missing_ok=True)
        if not listing:
            raise BackupFailedError(FailureReason.REMOTE_NOT_FOUND)
        try:
            manifest = manifest_from_json(json.loads(listing))
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise BackupFailedError(FailureReason.DAMAGED) from error
        if manifest.backup.id != backup_id:
            raise BackupFailedError(FailureReason.DAMAGED)
        return manifest

    def fetch(
        self,
        settings: RemoteSettings,
        folder: str,
        backup_id: str,
        contents: Collection[str],
        into: PendingBackup,
    ) -> None:
        """Se baja a una carpeta de `haciendose/`: si se corta, se borra al arrancar `copias`."""
        Backup.from_id(backup_id)
        wanted = [f"{COPIES_DIR}/{backup_id}/{DATABASE_NAME}", *_remote_paths(contents)]
        staging = self._backups / UNFINISHED_DIR / f"traer-{uuid4().hex}"
        try:
            self._download(settings, folder, wanted, staging)
            with target_errors():
                _keep_fetched(staging, backup_id, contents, into)
        finally:
            shutil.rmtree(staging, ignore_errors=True)

    def _download(
        self, settings: RemoteSettings, folder: str, wanted: Sequence[str], staging: Path
    ) -> None:
        """Con una lista, desde la raiz del `crypt`. Lo que falta, rclone se lo salta sin avisar."""
        with self._workspace() as home:
            variables = self._variables(settings, folder, home)
            listing = home / _FETCHING
            listing.write_text("".join(f"{path}\n" for path in wanted), encoding="utf-8")
            command = ["copy", f"{_CRYPT}:", str(staging), "--files-from-raw", str(listing)]
            try:
                self._run(command, variables, seconds=_UPLOAD_SECONDS)
            except BackupFailedError as failure:
                # Al traer, lo que se llena es el disco de aqui.
                if failure.reason is not FailureReason.REMOTE_FULL:
                    raise
                raise BackupFailedError(FailureReason.STORAGE_FULL) from failure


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


def _keep_fetched(
    staging: Path, backup_id: str, contents: Collection[str], into: PendingBackup
) -> None:
    """Cada contenido pasa por `add_content`, que da el sha256 de lo que ha leido."""
    database = staging / COPIES_DIR / backup_id / DATABASE_NAME
    if not database.is_file():
        raise BackupFailedError(FailureReason.DAMAGED)
    database.replace(into.database)
    for sha256 in contents:
        path = staging / _content_path(sha256)
        if not path.is_file():
            raise BackupFailedError(FailureReason.DAMAGED)
        with path.open("rb") as content:
            if into.add_content(content) != sha256:
                raise BackupFailedError(FailureReason.DAMAGED)
        path.unlink()


def _content_path(sha256: str) -> str:
    return f"{CONTENTS_DIR}/{sha256[:2]}/{sha256[2:4]}/{sha256}"


def _remote_paths(names: Collection[str]) -> list[str]:
    """Donde esta alli cada uno. Un nombre que no es de una copia ni de un contenido no se toca."""
    paths: list[str] = []
    for name in sorted(names):
        if _CONTENT.fullmatch(name):
            paths.append(_content_path(name))
        elif _is_backup(name):
            paths += [
                f"{COPIES_DIR}/{name}/{MANIFEST_NAME}",
                f"{COPIES_DIR}/{name}/{DATABASE_NAME}",
            ]
    return paths


def _listed_backups(listed: bytes) -> set[str]:
    """De cada `copias/<id>/lista.json`, su `<id>`. Una carpeta con otro nombre no es una copia."""
    found = set()
    for line in listed.decode(errors="replace").splitlines():
        parts = line.split("/")
        if len(parts) == 3 and parts[0] == COPIES_DIR and parts[2] == MANIFEST_NAME:
            found.add(parts[1])
    return {name for name in found if _is_backup(name)}


def _is_backup(name: str) -> bool:
    try:
        Backup.from_id(name)
    except NotABackupIdError:
        return False
    return True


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
