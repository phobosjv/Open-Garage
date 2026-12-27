"""Exportar: la copia en un tar cifrado por rclone, y la carpeta `exportacion/` (ops_contracts.md).

rclone cifra con su `crypt` sobre una carpeta local, sin cifrar el nombre. Asi el fichero se abre
en cualquier ordenador con rclone y la clave, sin la aplicacion (AC-007).

`exportacion/<id de la copia>/<fichero>`: la carpeta dice de que copia es, y la fecha del fichero,
cuando se termino.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tarfile
import tempfile
from collections.abc import Iterator, Mapping
from contextlib import contextmanager, suppress
from datetime import UTC, datetime, timedelta, tzinfo
from pathlib import Path
from typing import IO, BinaryIO
from uuid import uuid4

from pydantic import SecretStr

from app.contexts.ops.adapters.backup_folder import (
    CONTENTS_DIR,
    DATABASE_NAME,
    MANIFEST_NAME,
    UNFINISHED_DIR,
    save_names,
    target_errors,
)
from app.contexts.ops.domain.backup import (
    Backup,
    BackupFailedError,
    FailureReason,
    NotABackupIdError,
)
from app.contexts.ops.domain.export import Export, export_file_name
from app.contexts.ops.ports.backups import BackupStore, ExportFile

EXPORT_DIR = "exportacion"
# rclone anade `.bin` al nombre de lo que cifra, aunque no cifre el nombre.
ENCRYPTED_SUFFIX = ".bin"

_REMOTE = "exportacion"
_QUIET = ("--log-level", "ERROR")
# Lo que dice rclone si el disco se llena. Su texto no se guarda: solo el motivo (OPS-R012).
_DISK_FULL = ("no space left on device", "not enough space on the disk")
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_NO_CONFIG = "sin-configuracion.conf"


class RcloneExportPacker:
    def __init__(
        self, store: BackupStore, key: SecretStr | None, zone: tzinfo, program: str = "rclone"
    ) -> None:
        self._store = store
        self._key = key
        self._zone = zone
        self._program = program

    def pack(self, backup: Backup, target: Path) -> Path:
        """Un tar con `lista.json`, `base.db` y `ficheros/`, al vuelo: nada se guarda sin cifrar."""
        manifest = self._store.manifest(backup.id)
        name = export_file_name(backup, self._zone)
        with (
            self._encrypting(target, name.removesuffix(ENCRYPTED_SUFFIX)) as sink,
            tarfile.open(fileobj=sink, mode="w|", format=tarfile.USTAR_FORMAT) as tar,
        ):
            _add_path(tar, MANIFEST_NAME, self._store.manifest_file(backup.id))
            _add_path(tar, DATABASE_NAME, self._store.database_of(backup.id))
            for sha256 in sorted(set(manifest.files.values())):
                with self._store.open_content(sha256) as content:
                    _add(tar, f"{CONTENTS_DIR}/{sha256[:2]}/{sha256[2:4]}/{sha256}", content)
        return target / name

    @contextmanager
    def _encrypting(self, target: Path, name: str) -> Iterator[IO[bytes]]:
        environment = self._environment(target)
        with tempfile.TemporaryFile() as messages:
            # Las ordenes son fijas, y la clave va en el entorno: nunca en la linea de ordenes.
            process = subprocess.Popen(  # noqa: S603
                [self._program, "rcat", f"{_REMOTE}:{name}", *_QUIET],
                env=environment,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=messages,
            )
            sink = process.stdin
            if sink is None:
                raise RuntimeError("Sin entrada para rclone")
            try:
                yield sink
                sink.close()
            except BrokenPipeError:
                # rclone se ha parado antes de tiempo: su motivo, abajo.
                with suppress(BrokenPipeError):
                    sink.close()
            except BaseException:
                process.kill()
                process.wait()
                raise
            _ensure_success(process.wait(), messages)

    def _environment(self, target: Path) -> dict[str, str]:
        crypt = {
            "TYPE": "crypt",
            "REMOTE": str(target),
            "FILENAME_ENCRYPTION": "off",
            "DIRECTORY_NAME_ENCRYPTION": "false",
            "PASSWORD": self._obscured_key(target),
        }
        prefix = f"RCLONE_CONFIG_{_REMOTE.upper()}_"
        return _environment(target, {f"{prefix}{name}": value for name, value in crypt.items()})

    def _obscured_key(self, home: Path) -> str:
        """rclone solo la acepta asi. Le llega por su entrada, no por la linea de ordenes."""
        key = None if self._key is None else self._key.get_secret_value()
        if not key:
            raise BackupFailedError(FailureReason.NO_KEY)
        result = subprocess.run(  # noqa: S603
            [self._program, "obscure", "-"],
            input=key.encode(),
            env=_environment(home, {}),
            capture_output=True,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(f"rclone no ha preparado la clave: codigo {result.returncode}")
        return result.stdout.decode().strip()


def _environment(home: Path, extra: Mapping[str, str]) -> dict[str, str]:
    """Nada de lo que hay en `.env` (SEC-R015): solo lo que rclone necesita.

    Su configuracion, un fichero que no existe: todo va en el entorno. Windows no admite `nul`.
    """
    kept = {name: os.environ[name] for name in ("PATH", "SYSTEMROOT") if name in os.environ}
    config = str(home / _NO_CONFIG)
    return {**kept, "HOME": str(home), "RCLONE_CONFIG": config, **extra}


def _ensure_success(code: int, messages: IO[bytes]) -> None:
    if code == 0:
        return
    messages.seek(0)
    text = messages.read().decode(errors="replace").lower()
    if any(sign in text for sign in _DISK_FULL):
        raise BackupFailedError(FailureReason.STORAGE_FULL)
    # Sin su texto: podria llevar algo que no debe ir al registro (OPS-R012).
    raise RuntimeError(f"rclone ha terminado con el codigo {code}")


def _add_path(tar: tarfile.TarFile, name: str, path: Path) -> None:
    try:
        content = path.open("rb")
    except FileNotFoundError as error:
        raise BackupFailedError(FailureReason.DAMAGED) from error
    with content:
        _add(tar, name, content)


def _add(tar: tarfile.TarFile, name: str, content: BinaryIO) -> None:
    info = tarfile.TarInfo(name)
    info.size = os.fstat(content.fileno()).st_size
    info.mode = 0o644
    tar.addfile(info, content)


class LocalExportFolder:
    def __init__(self, target: Path) -> None:
        self._root = target.resolve()

    @contextmanager
    def workspace(self) -> Iterator[Path]:
        folder = self._root / UNFINISHED_DIR / f"exportacion-{uuid4().hex}"
        with target_errors():
            folder.mkdir(parents=True)
        try:
            yield folder
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def keep(self, file: Path, backup: Backup, finished_at: datetime) -> None:
        moment = _nanoseconds(finished_at)
        with target_errors():
            os.utime(file, ns=(moment, moment))
            staged = file.parent / backup.id
            staged.mkdir()
            file.replace(staged / file.name)
            folder = self._root / EXPORT_DIR
            self._discard(folder)
            folder.mkdir()
            staged.replace(folder / backup.id)
            save_names(folder, self._root)

    def current(self) -> ExportFile | None:
        folder = self._root / EXPORT_DIR
        if not folder.is_dir():
            return None
        found: list[ExportFile] = []
        with target_errors():
            for each in folder.iterdir():
                try:
                    backup = Backup.from_id(each.name)
                except NotABackupIdError:
                    continue
                for file in each.glob(f"*{ENCRYPTED_SUFFIX}"):
                    found.append(_export_file(backup, file))
        return max(found, key=lambda each: each.export.finished_at, default=None)

    def remove(self) -> None:
        with target_errors():
            self._discard(self._root / EXPORT_DIR)

    def _discard(self, folder: Path) -> None:
        """Primero sale de su sitio, de una vez; luego se borra."""
        if not folder.exists():
            return
        leaving = self._root / UNFINISHED_DIR / f"exportacion-{uuid4().hex}-borrando"
        leaving.parent.mkdir(exist_ok=True)
        folder.replace(leaving)
        save_names(folder.parent, self._root)
        shutil.rmtree(leaving)


def _export_file(backup: Backup, file: Path) -> ExportFile:
    status = file.stat()
    finished_at = _EPOCH + timedelta(microseconds=status.st_mtime_ns // 1000)
    return ExportFile(Export(backup, status.st_size, finished_at), file)


def _nanoseconds(moment: datetime) -> int:
    elapsed = moment - _EPOCH
    seconds = elapsed.days * 86_400 + elapsed.seconds
    return seconds * 1_000_000_000 + elapsed.microseconds * 1_000
