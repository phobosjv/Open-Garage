"""SEC-R008: ninguna ruta de usuario debe poder salir del almacen."""

from __future__ import annotations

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
