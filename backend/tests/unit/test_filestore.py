"""SEC-R008: ninguna ruta de usuario debe poder salir del almacen."""

from __future__ import annotations

import io
import os
import shutil
from pathlib import Path

import pytest

from app.platform.filestore import FileStore
from app.shared.errors import ValidationError


def test_relative_path_is_sharded_by_hash_prefix(tmp_path: Path) -> None:
    store = FileStore(tmp_path)

    result = store.relative_path_for("abcdef1234567890", ".PDF")

    assert result == "ab/cd/abcdef1234567890.pdf"


def test_path_inside_storage_root_is_resolved(tmp_path: Path) -> None:
    store = FileStore(tmp_path)

    result = store.resolve("ab/cd/fichero.pdf")

    assert result.is_relative_to(tmp_path)


def test_path_traversal_is_rejected(tmp_path: Path) -> None:
    store = FileStore(tmp_path)

    with pytest.raises(ValidationError):
        store.resolve("../../etc/passwd")


def _files(root: Path) -> list[Path]:
    return [path for path in root.rglob("*") if path.is_file()]


def test_written_file_is_read_whole_and_can_be_deleted(tmp_path: Path) -> None:
    store = FileStore(tmp_path)
    content = io.BytesIO(b"inventado")
    content.read()

    store.write("ab/cd/uno.txt", content)
    assert store.resolve("ab/cd/uno.txt").read_bytes() == b"inventado"

    store.delete("ab/cd/uno.txt")
    store.delete("ab/cd/uno.txt")
    assert _files(tmp_path) == []


def test_existing_file_is_never_replaced(tmp_path: Path) -> None:
    store = FileStore(tmp_path)
    store.write("ab/uno.txt", io.BytesIO(b"primero"))

    with pytest.raises(FileExistsError):
        store.write("ab/uno.txt", io.BytesIO(b"segundo"))

    assert store.resolve("ab/uno.txt").read_bytes() == b"primero"


class Broken(io.BytesIO):
    def read(self, size: int | None = -1) -> bytes:
        if self.tell():
            raise OSError("fallo simulado")
        return super().read(size)


def test_failed_write_leaves_nothing(tmp_path: Path) -> None:
    """AC-214: el disco se llena o lo subido se corta a medias."""
    with pytest.raises(OSError, match="fallo simulado"):
        FileStore(tmp_path).write("ab/uno.txt", Broken(bytes(3_000_000)))

    assert _files(tmp_path) == []


def test_written_file_survives_a_power_cut(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Se pide al disco que lo guarde ya: el fichero, sus dos carpetas y la raiz."""
    synced: list[int] = []
    monkeypatch.setattr(os, "fsync", synced.append)

    FileStore(tmp_path).write("ab/cd/uno.txt", io.BytesIO(b"inventado"))

    assert len(synced) == (4 if os.name == "posix" else 1)


def test_replacing_keeps_the_old_file_until_the_new_one_is_whole(tmp_path: Path) -> None:
    store = FileStore(tmp_path)
    store.replace("ab/uno.txt", io.BytesIO(b"primero"))
    assert store.resolve("ab/uno.txt").read_bytes() == b"primero"
    # Lo que dejaria un corte de luz.
    store.write("ab/uno.txt.new", io.BytesIO(b"a medi"))

    with pytest.raises(OSError, match="fallo simulado"):
        store.replace("ab/uno.txt", Broken(bytes(3_000_000)))

    assert store.resolve("ab/uno.txt").read_bytes() == b"primero"
    assert len(_files(tmp_path)) == 1

    store.replace("ab/uno.txt", io.BytesIO(b"segundo"))

    assert store.resolve("ab/uno.txt").read_bytes() == b"segundo"
    assert len(_files(tmp_path)) == 1


def test_nothing_outside_the_store_is_written_or_deleted(tmp_path: Path) -> None:
    outside = tmp_path / "fuera.txt"
    outside.write_text("intacto")
    store = FileStore(tmp_path / "almacen")

    with pytest.raises(ValidationError):
        store.write("../otro.txt", io.BytesIO(b"x"))
    with pytest.raises(ValidationError):
        store.delete("../fuera.txt")

    assert _files(tmp_path) == [outside]


def test_free_space_is_the_one_of_its_disk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    usage = {tmp_path.resolve(): shutil.disk_usage(tmp_path)._replace(free=123)}
    monkeypatch.setattr(shutil, "disk_usage", usage.__getitem__)

    assert FileStore(tmp_path).free_bytes() == 123
