"""Exportar e importar: la copia en un tar cifrado por rclone, y `exportacion/` (ops_contracts.md).

rclone cifra con su `crypt` sobre una carpeta local, sin cifrar el nombre. Asi el fichero se abre
en cualquier ordenador con rclone y la clave, sin la aplicacion (AC-007).

`exportacion/<id de la copia>/<fichero>`: la carpeta dice de que copia es, y la fecha del fichero,
cuando se termino.
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from collections.abc import Iterator, Mapping
from contextlib import contextmanager, suppress
from datetime import UTC, datetime, timedelta, tzinfo
from pathlib import Path
from typing import IO, Any, BinaryIO, cast
from uuid import uuid4

from pydantic import SecretStr

from app.contexts.ops.adapters.backup_folder import (
    CONTENTS_DIR,
    DATABASE_NAME,
    MANIFEST_NAME,
    UNFINISHED_DIR,
    manifest_from_json,
    save_names,
    target_errors,
)
from app.contexts.ops.domain.backup import (
    Backup,
    BackupFailedError,
    FailureReason,
    Manifest,
    NotABackupIdError,
)
from app.contexts.ops.domain.export import Export, export_file_name
from app.contexts.ops.ports.backups import BackupStore, ExportFile, PendingBackup

EXPORT_DIR = "exportacion"
# rclone anade `.bin` al nombre de lo que cifra, aunque no cifre el nombre.
ENCRYPTED_SUFFIX = ".bin"

_REMOTE = "exportacion"
_QUIET = ("--log-level", "ERROR")
# Lo que dice rclone si el disco se llena. Su texto no se guarda: solo el motivo (OPS-R012).
_DISK_FULL = ("no space left on device", "not enough space on the disk")
# Lo que dice rclone si el fichero no se abre con esta clave, o si no lo cifro rclone.
_NOT_AUTHENTIC = "failed to authenticate"
_NOT_ENCRYPTED = ("bad magic", "too short")
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_NO_CONFIG = "sin-configuracion.conf"
_CONTENT_NAME = re.compile(
    rf"{CONTENTS_DIR}/(?P<a>[0-9a-f]{{2}})/(?P<b>[0-9a-f]{{2}})/(?P<sha256>(?P=a)(?P=b)[0-9a-f]{{60}})"
)
# Una lista mayor no es de una exportacion: no cabria en la memoria de `copias`.
_MAX_MANIFEST_BYTES = 32 * 1024 * 1024
_COPY_CHUNK_BYTES = 1024 * 1024
# Lo que se espera a que rclone se pare, despues de cerrarle la salida.
_STOP_SECONDS = 30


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

    def unpack(self, source: Path, into: PendingBackup) -> Manifest:
        """Solo lo que lleva una exportacion: si hay algo mas, no lo es."""
        with self._decrypting(source) as stream:
            try:
                with tarfile.open(fileobj=stream, mode="r|") as tar:
                    return _unpack_members(tar, into)
            except tarfile.TarError as error:
                raise BackupFailedError(FailureReason.NOT_AN_EXPORT) from error

    @contextmanager
    def _decrypting(self, source: Path) -> Iterator[IO[bytes]]:
        """Si rclone no ha podido abrirlo, su motivo manda sobre lo que haya fallado al leerlo."""
        environment = self._environment(source.parent)
        with tempfile.TemporaryFile() as messages:
            name = source.name.removesuffix(ENCRYPTED_SUFFIX)
            process = subprocess.Popen(  # noqa: S603
                [self._program, "cat", f"{_REMOTE}:{name}", *_QUIET],
                env=environment,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=messages,
            )
            if process.stdout is None:
                raise RuntimeError("Sin salida de rclone")
            counted = _Counted(process.stdout)
            stream = io.BufferedReader(counted, _COPY_CHUNK_BYTES)
            try:
                yield stream
                counted.drain()
            except BaseException:
                # Si ya habia cerrado su salida, rclone se paro solo: su motivo explica el fallo.
                stopped_alone = counted.ended
                stream.close()
                code = _stopped(process)
                if stopped_alone:
                    _ensure_opened(code, messages, counted.read_bytes)
                raise
            stream.close()
            code = process.wait()
            _ensure_opened(code, messages, counted.read_bytes)
            if code != 0:
                raise RuntimeError(f"rclone ha terminado con el codigo {code}")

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


def _ensure_opened(code: int, messages: IO[bytes], read_bytes: int) -> None:
    """Si para a mitad, el fichero esta danado, diga lo que diga: cada version lo dice a su modo.

    Sin haber dado nada, la clave no es esta, o no lo cifro rclone.
    """
    if code == 0:
        return
    if read_bytes > 0:
        raise BackupFailedError(FailureReason.DAMAGED)
    messages.seek(0)
    text = messages.read().decode(errors="replace").lower()
    if _NOT_AUTHENTIC in text:
        raise BackupFailedError(FailureReason.WRONG_KEY)
    if any(sign in text for sign in _NOT_ENCRYPTED):
        raise BackupFailedError(FailureReason.NOT_AN_EXPORT)


def _stopped(process: subprocess.Popen[bytes]) -> int:
    try:
        return process.wait(timeout=_STOP_SECONDS)
    except subprocess.TimeoutExpired:
        process.kill()
        return process.wait()


class _Counted(io.RawIOBase):
    """Lo que da rclone, contado."""

    def __init__(self, stream: IO[bytes]) -> None:
        super().__init__()
        self._stream = stream
        self.read_bytes = 0
        self.ended = False  # rclone ha cerrado su salida

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: Any) -> int:  # Any: un buffer escribible, como lo da io
        data = self._stream.read(len(buffer))
        if not data and len(buffer) > 0:
            self.ended = True
        buffer[: len(data)] = data
        self.read_bytes += len(data)
        return len(data)

    def drain(self) -> None:
        """Lo que queda tras el final del tar: si no se lee, rclone se queda esperando."""
        while self._stream.read(_COPY_CHUNK_BYTES):
            pass

    def close(self) -> None:
        self._stream.close()
        super().close()


def _unpack_members(tar: tarfile.TarFile, into: PendingBackup) -> Manifest:
    manifest: Manifest | None = None
    has_database = False
    for member in tar:
        content = tar.extractfile(member) if member.isfile() else None
        if content is None:
            raise BackupFailedError(FailureReason.NOT_AN_EXPORT)
        if member.name == MANIFEST_NAME and manifest is None:
            manifest = _read_manifest(content, member.size)
        elif member.name == DATABASE_NAME and not has_database:
            _copy_database(content, into.database)
            has_database = True
        else:
            # Es un BufferedReader, aunque typeshed lo de como IO[bytes].
            _unpack_content(member.name, cast("BinaryIO", content), into)
    if manifest is None or not has_database:
        raise BackupFailedError(FailureReason.NOT_AN_EXPORT)
    return manifest


def _read_manifest(content: IO[bytes], size: int) -> Manifest:
    if size > _MAX_MANIFEST_BYTES:
        raise BackupFailedError(FailureReason.NOT_AN_EXPORT)
    try:
        return manifest_from_json(json.loads(content.read()))
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise BackupFailedError(FailureReason.NOT_AN_EXPORT) from error


def _copy_database(content: IO[bytes], target: Path) -> None:
    with target_errors(), target.open("xb") as copy:
        shutil.copyfileobj(content, copy, _COPY_CHUNK_BYTES)
        copy.flush()
        os.fsync(copy.fileno())


def _unpack_content(name: str, content: BinaryIO, into: PendingBackup) -> None:
    found = _CONTENT_NAME.fullmatch(name)
    if found is None:
        raise BackupFailedError(FailureReason.NOT_AN_EXPORT)
    if into.add_content(content) != found["sha256"]:
        raise BackupFailedError(FailureReason.DAMAGED)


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
