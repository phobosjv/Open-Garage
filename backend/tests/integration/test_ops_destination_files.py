"""secretos/: los datos de acceso del destino, en un disco de verdad (OPS-R007, ADR-0025)."""

from __future__ import annotations

import base64
import json
import os
import stat
from dataclasses import replace
from pathlib import Path

import pytest

from app.contexts.ops.adapters import destination_files
from app.contexts.ops.adapters.destination_files import (
    CURRENT_NAME,
    NEW_NAME,
    LocalDestinationSettings,
)
from app.contexts.ops.domain.destination import RemoteSettings, S3Settings, SftpSettings

S3 = S3Settings(
    endpoint="https://s3.example.com",
    region="",
    bucket="copias-del-taller",
    access_key_id="clave-de-prueba",
    secret_access_key="secreto-de-prueba",
)
SFTP = SftpSettings(
    host="copias.example.net",
    port=23,
    user="taller",
    password="contraseña de prueba",
    folder="open-garage",
    host_key="[copias.example.net]:23 ssh-ed25519 AAAA",
)
posix = pytest.mark.skipif(os.name != "posix", reason="Windows no tiene permisos de Unix")


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    return tmp_path / "secretos"


def _read(path: Path) -> dict[str, object]:
    loaded: dict[str, object] = json.loads(path.read_text(encoding="utf-8"))
    return loaded


def test_the_new_settings_are_kept_apart_to_be_tested(folder: Path) -> None:
    LocalDestinationSettings(folder).save_new(S3)

    assert _read(folder / NEW_NAME) == {
        "format": 1,
        "kind": "s3",
        "endpoint": "https://s3.example.com",
        "region": "",
        "bucket": "copias-del-taller",
        "access_key_id": "clave-de-prueba",
        "secret_access_key": "secreto-de-prueba",
    }
    assert not (folder / CURRENT_NAME).exists()


def test_new_settings_replace_others_being_tested_and_leave_nothing_half_written(
    folder: Path,
) -> None:
    settings = LocalDestinationSettings(folder)
    settings.save_new(S3)

    settings.save_new(SFTP)

    assert _read(folder / NEW_NAME) == {
        "format": 1,
        "kind": "sftp",
        "host": "copias.example.net",
        "port": 23,
        "user": "taller",
        "password": "contraseña de prueba",
        "folder": "open-garage",
        "host_key": "[copias.example.net]:23 ssh-ed25519 AAAA",
    }
    assert sorted(path.name for path in folder.iterdir()) == [NEW_NAME]


@posix
def test_only_their_owner_can_read_them(folder: Path) -> None:
    LocalDestinationSettings(folder).save_new(S3)

    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    assert stat.S_IMODE((folder / NEW_NAME).stat().st_mode) == 0o600


def test_a_failed_write_leaves_the_previous_ones(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sin disco, por ejemplo: ni se quedan a medias ni se pierden los que habia."""
    settings = LocalDestinationSettings(folder)
    settings.save_new(S3)

    def no_room(descriptor: int) -> None:
        raise OSError("sin sitio")

    monkeypatch.setattr(destination_files.os, "fsync", no_room)
    with pytest.raises(OSError, match="sin sitio"):
        settings.save_new(SFTP)

    assert _read(folder / NEW_NAME)["kind"] == "s3"
    assert sorted(path.name for path in folder.iterdir()) == [NEW_NAME]


def test_discarding_the_new_ones_keeps_the_current_ones(folder: Path) -> None:
    settings = LocalDestinationSettings(folder)
    settings.save_new(S3)
    (folder / CURRENT_NAME).write_text("{}", encoding="utf-8")

    settings.discard_new()
    settings.discard_new()

    assert sorted(path.name for path in folder.iterdir()) == [CURRENT_NAME]


def test_removing_takes_both_away(folder: Path) -> None:
    settings = LocalDestinationSettings(folder)
    settings.save_new(S3)
    (folder / CURRENT_NAME).write_text("{}", encoding="utf-8")

    settings.remove()

    assert list(folder.iterdir()) == []


def test_with_nothing_saved_there_is_nothing_to_remove(folder: Path) -> None:
    settings = LocalDestinationSettings(folder)

    settings.discard_new()
    settings.remove()

    assert not folder.exists()


# Con una huella bien formada: al leerlos se comprueban otra vez.
CHECKED_SFTP = replace(
    SFTP,
    host_key="[copias.example.net]:23 ssh-ed25519 "
    + base64.b64encode(b"\x00\x00\x00\x0bssh-ed25519" + bytes(36)).decode(),
)


@pytest.mark.parametrize("settings", [S3, CHECKED_SFTP])
def test_the_new_ones_are_read_as_they_were_saved(folder: Path, settings: RemoteSettings) -> None:
    files = LocalDestinationSettings(folder)
    files.save_new(settings)

    assert files.new() == settings


def test_without_new_ones_there_is_nothing_to_read_or_promote(folder: Path) -> None:
    """Se desconecto mientras esperaba su prueba."""
    files = LocalDestinationSettings(folder)

    assert files.new() is None
    assert files.promote_new() is False


def test_the_new_ones_take_the_place_of_the_current_ones(folder: Path) -> None:
    files = LocalDestinationSettings(folder)
    (folder / CURRENT_NAME).parent.mkdir(parents=True)
    (folder / CURRENT_NAME).write_text("{}", encoding="utf-8")
    files.save_new(SFTP)

    assert files.promote_new() is True

    assert sorted(path.name for path in folder.iterdir()) == [CURRENT_NAME]
    assert _read(folder / CURRENT_NAME)["kind"] == "sftp"


def test_new_ones_of_an_unknown_format_are_not_used(folder: Path) -> None:
    """Puede que los haya escrito otra version."""
    folder.mkdir()
    (folder / NEW_NAME).write_text('{"format": 2, "kind": "s3"}', encoding="utf-8")

    with pytest.raises(ValueError, match="formato"):
        LocalDestinationSettings(folder).new()


@pytest.mark.parametrize("settings", [S3, CHECKED_SFTP])
def test_the_current_ones_are_those_that_were_promoted(
    folder: Path, settings: RemoteSettings
) -> None:
    """Con ellos sube `copias`. Hasta que se prueban, los nuevos no cuentan."""
    files = LocalDestinationSettings(folder)
    assert files.current() is None

    files.save_new(settings)
    assert files.current() is None

    files.promote_new()
    assert files.current() == settings


def test_current_ones_of_an_unknown_format_are_not_used(folder: Path) -> None:
    folder.mkdir()
    (folder / CURRENT_NAME).write_text('{"format": 2, "kind": "s3"}', encoding="utf-8")

    with pytest.raises(ValueError, match="formato"):
        LocalDestinationSettings(folder).current()
