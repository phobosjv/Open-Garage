"""Importar una copia exportada, con rclone de verdad (AC-008, AC-209, AC-210, OPS-R004).

Donde rclone no esta instalado, las que lo usan se omiten. En la imagen de `copias` y en la CI,
si esta.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import tarfile
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from identity_support import FakeClock
from ops_support import FILES, Install, sha
from pydantic import SecretStr

from app.contexts.ops.adapters.backup_folder import LocalBackupStore
from app.contexts.ops.adapters.exports import RcloneExportPacker
from app.contexts.ops.adapters.imports import LocalImportInbox
from app.contexts.ops.adapters.live_data import SqliteLiveDatabase
from app.contexts.ops.adapters.state_db import SqliteOpsState
from app.contexts.ops.application import importing
from app.contexts.ops.application.importing import ImportBackup
from app.contexts.ops.domain.backup import (
    MIN_FREE_BYTES,
    Backup,
    BackupFailedError,
    BackupOrigin,
    FailureReason,
)
from app.contexts.ops.domain.request import BackupRequest, RequestKind, RequestStatus
from app.shared.audit import AuditEntry
from app.shared.errors import StorageFullError, ValidationError
from app.shared.principal import Principal, Role

needs_rclone = pytest.mark.skipif(
    shutil.which("rclone") is None, reason="Falta rclone, que trae la imagen de copias"
)

KEY = "una clave inventada para las pruebas, larga"
OTHER_KEY = "otra clave inventada para las pruebas, larga"
MADRID = ZoneInfo("Europe/Madrid")
DAWN = datetime(2026, 12, 20, 2, 0, tzinfo=UTC)
ADMIN = Principal(account_id="ana", workshop_id="taller-de-ana", role=Role.ADMIN)
# Mas de un bloque del cifrado, que es de 64 KiB: asi se puede cortar a mitad.
BIG = bytes(range(256)) * 1024
BIG_MEMBER = f"ficheros/{sha(BIG)[:2]}/{sha(BIG)[2:4]}/{sha(BIG)}"


class RecordedLog:
    def __init__(self) -> None:
        self.entries: list[AuditEntry] = []

    def record(self, entry: AuditEntry) -> None:
        self.entries.append(entry)


@pytest.fixture
def install(tmp_path: Path) -> Install:
    """Donde se importa. Aun sin copias: no tiene ningun contenido."""
    return Install(tmp_path)


@pytest.fixture
def there(tmp_path: Path) -> Install:
    """Otra instalacion, con una copia de madrugada."""
    root = tmp_path / "alli"
    root.mkdir()
    other = Install(root)
    other.put("grande.bin", BIG)
    other.take().run(BackupOrigin.DAILY, DAWN)
    return other


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def log() -> RecordedLog:
    return RecordedLog()


def importer(
    install: Install,
    clock: FakeClock,
    log: RecordedLog,
    *,
    key: str = KEY,
    free: Callable[[Path], int] = lambda _path: 10 * MIN_FREE_BYTES,
) -> ImportBackup:
    store = LocalBackupStore(install.backups, disk_free=free)
    return ImportBackup(
        store,
        RcloneExportPacker(store, SecretStr(key), MADRID),
        LocalImportInbox(install.backups),
        SqliteLiveDatabase(install.database),
        SqliteOpsState(install.backups),
        log,
        clock,
        has_key=bool(key),
    )


def exported(there: Install, key: str = KEY) -> bytes:
    """Lo que se descarga al exportar la copia de `there`."""
    folder = there.backups / "fuera"
    folder.mkdir(exist_ok=True)
    backup = Backup(BackupOrigin.DAILY, DAWN)
    return (
        RcloneExportPacker(there.store(), SecretStr(key), MADRID).pack(backup, folder).read_bytes()
    )


def encrypted(plain: bytes, folder: Path, key: str = KEY) -> bytes:
    """Cifrado con rclone, como una exportacion, pero con lo que se quiera dentro."""
    folder.mkdir(exist_ok=True)
    no_config = {"RCLONE_CONFIG": str(folder / "sin-configuracion.conf")}
    obscured = subprocess.run(
        ["rclone", "obscure", "-"],
        input=key.encode(),
        env=os.environ | no_config,
        check=True,
        capture_output=True,
    )
    crypt = {
        "RCLONE_CONFIG_CIFRAR_TYPE": "crypt",
        "RCLONE_CONFIG_CIFRAR_REMOTE": str(folder),
        "RCLONE_CONFIG_CIFRAR_FILENAME_ENCRYPTION": "off",
        "RCLONE_CONFIG_CIFRAR_PASSWORD": obscured.stdout.decode().strip(),
    }
    env = os.environ | no_config | crypt
    subprocess.run(["rclone", "rcat", "cifrar:hecho.tar"], input=plain, env=env, check=True)
    return (folder / "hecho.tar.bin").read_bytes()


def tar_of(members: dict[str, bytes]) -> bytes:
    plain = io.BytesIO()
    with tarfile.open(fileobj=plain, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name, content in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(content)
            tar.addfile(info, io.BytesIO(content))
    return plain.getvalue()


def from_there(there: Install, **changes: bytes | None) -> dict[str, bytes]:
    """Lo que lleva la exportacion de `there`, con cambios. None quita ese miembro."""
    backup_id = Backup(BackupOrigin.DAILY, DAWN).id
    store = there.store()
    found = {
        "lista.json": store.manifest_file(backup_id).read_bytes(),
        "base.db": store.database_of(backup_id).read_bytes(),
    }
    for content in [*FILES.values(), BIG]:
        digest = sha(content)
        found[f"ficheros/{digest[:2]}/{digest[2:4]}/{digest}"] = content
    for name, content in changes.items():
        found.pop(name, None)
        if content is not None:
            found[name] = content
    return found


def waiting(install: Install, content: bytes) -> None:
    incoming = LocalImportInbox(install.backups).receive()
    incoming.write(content)
    incoming.keep()


def asked(clock: FakeClock) -> BackupRequest:
    return BackupRequest.new(RequestKind.IMPORT, clock(), requested_by="ana").started(clock())


def left_in_inbox(install: Install) -> list[str]:
    inbox = install.backups / "entrada"
    return sorted(path.name for path in inbox.iterdir()) if inbox.is_dir() else []


def assert_nothing_imported(install: Install, log: RecordedLog) -> None:
    assert install.store().list() == []
    assert install.unfinished() == []
    assert left_in_inbox(install) == []
    assert log.entries == []


@needs_rclone
def test_an_export_from_another_install_comes_back_as_an_imported_backup(
    install: Install, there: Install, clock: FakeClock, log: RecordedLog
) -> None:
    """AC-008: con la fecha de la importacion, lo mismo que la original, y queda anotado."""
    waiting(install, exported(there))
    original = there.store().manifest(Backup(BackupOrigin.DAILY, DAWN).id)

    backup = importer(install, clock, log).run(asked(clock))

    assert backup == Backup(BackupOrigin.IMPORTED, clock())
    assert backup.expires_at == backup.created_at + timedelta(days=2)
    store = install.store()
    assert store.list() == [backup]
    manifest = store.manifest(backup.id)
    assert (manifest.files, manifest.bytes) == (original.files, original.bytes)
    assert (manifest.app_version, manifest.schema_revision) == ("0.1.0", "rev1")
    assert not store.missing_files(manifest.files)
    assert store.database_of(backup.id).read_bytes() == (
        there.store().database_of(original.backup.id).read_bytes()
    )
    assert [(e.action, e.target_id, e.actor_account_id) for e in log.entries] == [
        ("backup.imported", backup.id, "ana")
    ]
    assert left_in_inbox(install) == []
    assert install.unfinished() == []


@needs_rclone
def test_on_the_same_server_its_contents_are_not_repeated(
    there: Install, clock: FakeClock, log: RecordedLog
) -> None:
    contents = there.contents()
    waiting(there, exported(there))

    backup = importer(there, clock, log).run(asked(clock))

    assert backup in there.store().list()
    assert there.contents() == contents


def outside_list(there: Install) -> bytes:
    """Una lista que pide un fichero fuera de su carpeta."""
    listing = json.loads(from_there(there)["lista.json"])
    listing["files"] = {"../fuera": "a" * 64}
    return tar_of(from_there(there, **{"lista.json": json.dumps(listing).encode()}))


def sealed(build: Callable[[Install], bytes]) -> Callable[[Install, Path], bytes]:
    """Lo que hace `build`, cifrado con esta clave."""
    return lambda there, folder: encrypted(build(there), folder)


def changed(**changes: bytes | None) -> Callable[[Install, Path], bytes]:
    return sealed(lambda there: tar_of(from_there(there, **changes)))


NOT_EXPORT, DAMAGED = FailureReason.NOT_AN_EXPORT, FailureReason.DAMAGED
REFUSED = [
    # AC-209: no se abre con esta clave.
    pytest.param(
        lambda there, _: exported(there, key=OTHER_KEY), FailureReason.WRONG_KEY, id="other_key"
    ),
    # Se abre con esta clave, pero le falta el final: no es la clave, es el fichero.
    pytest.param(lambda there, _: exported(there)[:-1000], DAMAGED, id="cut"),
    pytest.param(lambda _there, _: b"RCLONE\x00\x00", NOT_EXPORT, id="too_short"),
    # Cifrado con esta clave, pero no es lo que hace la aplicacion.
    pytest.param(sealed(lambda _there: b"esto no es un tar " * 100), NOT_EXPORT, id="not_a_tar"),
    pytest.param(changed(**{"otra/cosa": b"x"}), NOT_EXPORT, id="extra"),
    pytest.param(changed(**{"lista.json": None}), NOT_EXPORT, id="no_list"),
    pytest.param(changed(**{"base.db": None}), NOT_EXPORT, id="no_db"),
    pytest.param(changed(**{"lista.json": b"{}"}), NOT_EXPORT, id="bad_list"),
    pytest.param(sealed(outside_list), NOT_EXPORT, id="list_outside"),
    # Un contenido que no cuadra con su sha256, uno que falta o una base de datos danada.
    pytest.param(changed(**{BIG_MEMBER: b"otra"}), DAMAGED, id="changed"),
    pytest.param(changed(**{BIG_MEMBER: None}), DAMAGED, id="missing"),
    pytest.param(changed(**{"base.db": b"no es una base de datos"}), DAMAGED, id="bad_database"),
]


@needs_rclone
@pytest.mark.parametrize(("made", "reason"), REFUSED)
def test_what_does_not_open_or_is_not_an_export_is_refused_and_removed(
    install: Install,
    there: Install,
    clock: FakeClock,
    log: RecordedLog,
    tmp_path: Path,
    made: Callable[[Install, Path], bytes],
    reason: FailureReason,
) -> None:
    """AC-209: falla con su motivo, el fichero se borra y no queda nada a medias."""
    waiting(install, made(there, tmp_path / "cifrado"))

    with pytest.raises(BackupFailedError) as failure:
        importer(install, clock, log).run(asked(clock))

    assert failure.value.reason is reason
    assert_nothing_imported(install, log)


@pytest.mark.parametrize(
    ("key", "free", "reason"),
    [
        ("", 10 * MIN_FREE_BYTES, FailureReason.NO_KEY),
        (KEY, MIN_FREE_BYTES, FailureReason.STORAGE_FULL),
    ],
    ids=["no_key", "no_room"],
)
def test_without_a_key_or_room_nothing_is_written(
    install: Install, clock: FakeClock, log: RecordedLog, key: str, free: int, reason: FailureReason
) -> None:
    """AC-208 y OPS-R004: antes de descifrar nada. El fichero se borra igual."""
    waiting(install, b"RCLONE\x00\x00" + b"lo que sigue, inventado")

    with pytest.raises(BackupFailedError) as failure:
        importer(install, clock, log, key=key, free=lambda _path: free).run(asked(clock))

    assert failure.value.reason is reason
    assert_nothing_imported(install, log)


def test_only_what_starts_like_rclone_is_written(
    install: Install, clock: FakeClock, log: RecordedLog
) -> None:
    """API-R005 y AC-209: se mira antes de escribir el primer byte."""
    receiving = importer(install, clock, log).receive(ADMIN, 1000)
    receiving.write(b"%PDF")
    assert left_in_inbox(install) == []

    with pytest.raises(ValidationError) as refused:
        receiving.write(b"-1.7 un documento inventado")
    receiving.discard()

    assert refused.value.details == {"fields": ["file"]}
    assert left_in_inbox(install) == []


def test_a_file_that_arrives_in_pieces_waits_for_copias(
    install: Install, clock: FakeClock, log: RecordedLog
) -> None:
    pieces = [b"RCL", b"ONE\x00", b"\x00 y lo que sigue, inventado"]
    receiving = importer(install, clock, log).receive(ADMIN, 1000)
    for piece in pieces:
        receiving.write(piece)

    request = receiving.finish()

    assert (request.kind, request.status, request.requested_by) == (
        RequestKind.IMPORT,
        RequestStatus.PENDING,
        "ana",
    )
    found = LocalImportInbox(install.backups).waiting()
    assert found is not None
    assert found.path.read_bytes() == b"".join(pieces)
    assert left_in_inbox(install) == ["importacion.tar.bin"]


def test_while_it_arrives_it_stops_if_the_disk_fills(
    install: Install, clock: FakeClock, log: RecordedLog, monkeypatch: pytest.MonkeyPatch
) -> None:
    """OPS-R004: el disco se comparte, y otros pueden llenarlo mientras llega."""
    monkeypatch.setattr(importing, "ROOM_CHECK_BYTES", 8)
    free = iter([10 * MIN_FREE_BYTES, MIN_FREE_BYTES])
    receiving = importer(install, clock, log, free=lambda _path: next(free)).receive(ADMIN, 1000)

    with pytest.raises(StorageFullError):
        receiving.write(b"RCLONE\x00\x00" + b"lo que sigue")
    receiving.discard()

    assert left_in_inbox(install) == []


def test_at_start_cut_uploads_go_and_a_file_nobody_will_import_too(
    install: Install, clock: FakeClock, log: RecordedLog
) -> None:
    waiting(install, b"RCLONE\x00\x00 inventado")
    (install.backups / "entrada" / "cortada.parcial").write_bytes(b"una subida cortada")
    pending = BackupRequest.new(RequestKind.IMPORT, clock(), requested_by="ana")
    SqliteOpsState(install.backups).enqueue(pending)

    importer(install, clock, log).clean_inbox()
    assert left_in_inbox(install) == ["importacion.tar.bin"]

    SqliteOpsState(install.backups).save(
        pending.started(clock()).failed(clock(), FailureReason.INTERRUPTED)
    )
    importer(install, clock, log).clean_inbox()
    assert left_in_inbox(install) == []
