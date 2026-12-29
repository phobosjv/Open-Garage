"""Las copias del servidor, en BACKUP_TARGET_PATH (ops_contracts.md).

- `copias/<id>/`, con `base.db` y `lista.json`: las terminadas.
- `ficheros/ab/cd/<sha256>`: el contenido de cada fichero, una sola vez.
- `haciendose/<id>/`: la que se esta haciendo.
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import re
import shutil
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO
from uuid import uuid4

from app.contexts.ops.domain.backup import (
    MANIFEST_FORMAT,
    Backup,
    BackupFailedError,
    FailureReason,
    Manifest,
    NotABackupIdError,
)

COPIES_DIR = "copias"
CONTENTS_DIR = "ficheros"
UNFINISHED_DIR = "haciendose"
DATABASE_NAME = "base.db"
MANIFEST_NAME = "lista.json"

_CHUNK_BYTES = 1024 * 1024
_SHA256 = re.compile(r"[0-9a-f]{64}")
_MOMENT = "%Y-%m-%dT%H:%M:%SZ"


@contextmanager
def target_errors() -> Iterator[None]:
    """El disco lleno, o uno que no esta montado: el motivo, sin el texto del error."""
    try:
        yield
    except OSError as error:
        reason = (
            FailureReason.STORAGE_FULL
            if error.errno == errno.ENOSPC
            else FailureReason.TARGET_UNAVAILABLE
        )
        raise BackupFailedError(reason) from error


def save_names(folder: Path, root: Path) -> None:
    """El nombre de un fichero lo guarda su carpeta.

    Windows no lo permite, y alli solo se desarrolla.
    """
    if os.name != "posix":
        return
    for each in (folder, *folder.parents):
        descriptor = os.open(each, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        if each == root:
            return


def _content_path(root: Path, sha256: str) -> Path:
    return root / CONTENTS_DIR / sha256[:2] / sha256[2:4] / sha256


def _disk_free(path: Path) -> int:
    return shutil.disk_usage(path).free


class LocalBackupStore:
    def __init__(self, target: Path, disk_free: Callable[[Path], int] = _disk_free) -> None:
        self._root = target.resolve()
        self._disk_free = disk_free

    def free_bytes(self) -> int:
        with target_errors():
            self._root.mkdir(parents=True, exist_ok=True)
            return self._disk_free(self._root)

    def list(self) -> Sequence[Backup]:
        folder = self._root / COPIES_DIR
        if not folder.is_dir():
            return []
        backups: list[Backup] = []
        for each in folder.iterdir():
            if not each.is_dir():
                continue
            try:
                backups.append(Backup.from_id(each.name))
            except NotABackupIdError:
                continue
        return sorted(backups, key=lambda backup: backup.created_at)

    def missing_files(self, contents: Mapping[str, str]) -> Collection[str]:
        return {
            sha256
            for sha256 in contents.values()
            if not _content_path(self._root, sha256).is_file()
        }

    def begin(self, backup_id: str) -> LocalPendingBackup:
        Backup.from_id(backup_id)
        folder = self._root / UNFINISHED_DIR / backup_id
        with target_errors():
            folder.mkdir(parents=True)
        return LocalPendingBackup(self._root, folder)

    def manifest(self, backup_id: str) -> Manifest:
        Backup.from_id(backup_id)
        path = self._root / COPIES_DIR / backup_id / MANIFEST_NAME
        try:
            return manifest_from_json(json.loads(path.read_bytes()))
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise BackupFailedError(FailureReason.DAMAGED) from error

    def manifest_file(self, backup_id: str) -> Path:
        Backup.from_id(backup_id)
        return self._root / COPIES_DIR / backup_id / MANIFEST_NAME

    def database_of(self, backup_id: str) -> Path:
        Backup.from_id(backup_id)
        return self._root / COPIES_DIR / backup_id / DATABASE_NAME

    def open_content(self, sha256: str) -> BinaryIO:
        if not _SHA256.fullmatch(sha256):
            raise BackupFailedError(FailureReason.DAMAGED)
        try:
            return _content_path(self._root, sha256).open("rb")
        except FileNotFoundError as error:
            raise BackupFailedError(FailureReason.DAMAGED) from error

    def remove(self, backup_id: str) -> None:
        """Primero sale de la lista, de una vez; luego se borra. Si se corta, no queda a medias."""
        Backup.from_id(backup_id)
        folder = self._root / COPIES_DIR / backup_id
        if not folder.is_dir():
            return
        with target_errors():
            leaving = self._root / UNFINISHED_DIR / f"{backup_id}-borrando"
            leaving.parent.mkdir(exist_ok=True)
            folder.replace(leaving)
            save_names(folder.parent, self._root)
            shutil.rmtree(leaving)

    def unused_files(self) -> Collection[str]:
        """Si la lista de una copia no se puede leer, falla: no se sabe que usa."""
        used = {
            sha256 for backup in self.list() for sha256 in self.manifest(backup.id).files.values()
        }
        with target_errors():
            stored = sorted((self._root / CONTENTS_DIR).glob("*/*/*"))
            return [
                path.name
                for path in stored
                if path.is_file() and _SHA256.fullmatch(path.name) and path.name not in used
            ]

    def remove_files(self, contents: Collection[str]) -> None:
        """Y las carpetas que quedan vacias."""
        with target_errors():
            for sha256 in contents:
                if _SHA256.fullmatch(sha256):
                    _content_path(self._root, sha256).unlink(missing_ok=True)
            for folder in sorted((self._root / CONTENTS_DIR).glob("*/*"), reverse=True):
                if folder.is_dir() and not any(folder.iterdir()):
                    folder.rmdir()

    def remove_unused_files(self) -> int:
        """Los dos pasos de una vez, y cuantos. Si la lista de una copia no se puede leer, no se
        borra nada."""
        unused = self.unused_files()
        self.remove_files(unused)
        return len(unused)

    def discard_unfinished(self) -> None:
        """Lo que dejo una copia cortada, o un borrado. Al arrancar, antes de nada (OPS-R003)."""
        folder = self._root / UNFINISHED_DIR
        if not folder.is_dir():
            return
        with target_errors():
            for each in folder.iterdir():
                shutil.rmtree(each)


class LocalPendingBackup:
    def __init__(self, root: Path, folder: Path) -> None:
        self._root = root
        self._folder = folder

    @property
    def database(self) -> Path:
        return self._folder / DATABASE_NAME

    def add_content(self, content: BinaryIO) -> str:
        # Dentro de su carpeta: si se corta, lo que deja se va con ella.
        partial = self._folder / f"{uuid4().hex}.parcial"
        digest = hashlib.sha256()
        with target_errors():
            with partial.open("xb") as target:
                for chunk in iter(lambda: content.read(_CHUNK_BYTES), b""):
                    digest.update(chunk)
                    target.write(chunk)
                target.flush()
                os.fsync(target.fileno())
            final = _content_path(self._root, digest.hexdigest())
            final.parent.mkdir(parents=True, exist_ok=True)
            partial.replace(final)
            save_names(final.parent, self._root)
        return digest.hexdigest()

    def finish(self, manifest: Manifest) -> None:
        with target_errors():
            listing = self._folder / MANIFEST_NAME
            with listing.open("xb") as target:
                target.write(json.dumps(_manifest_to_json(manifest), indent=1).encode())
                target.flush()
                os.fsync(target.fileno())
            copies = self._root / COPIES_DIR
            copies.mkdir(exist_ok=True)
            self._folder.replace(copies / self._folder.name)
            save_names(copies, self._root)
            save_names(self._folder.parent, self._root)

    def abandon(self) -> None:
        shutil.rmtree(self._folder, ignore_errors=True)


def _manifest_to_json(manifest: Manifest) -> dict[str, Any]:
    backup = manifest.backup
    return {
        "format": MANIFEST_FORMAT,
        "id": backup.id,
        "origin": backup.origin.value,
        "created_at": backup.created_at.strftime(_MOMENT),
        "app_version": manifest.app_version,
        "schema_revision": manifest.schema_revision,
        "files": dict(manifest.files),
        "bytes": manifest.bytes,
    }


def manifest_from_json(data: Any) -> Manifest:  # Any: es lo que da json.loads
    """Puede venir de fuera, en una importacion: nada que no sea lo esperado."""
    if data["format"] != MANIFEST_FORMAT:
        raise ValueError("Formato desconocido")
    files = data["files"]
    for path, sha256 in files.items():
        relative = PurePosixPath(path)
        if relative.is_absolute() or ".." in relative.parts or not _SHA256.fullmatch(sha256):
            raise ValueError("Fichero no valido")
    return Manifest(
        backup=Backup.from_id(data["id"]),
        app_version=str(data["app_version"]),
        schema_revision=str(data["schema_revision"]),
        files={str(path): str(sha256) for path, sha256 in files.items()},
        bytes=int(data["bytes"]),
    )
