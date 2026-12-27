"""Una exportacion: una copia entera y cifrada, para descargarla o importarla (OPS-R005)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta, tzinfo

from app.contexts.ops.domain.backup import Backup, BackupOrigin, Manifest

# Se guarda solo la ultima, y a las 24 horas se borra (OPS-R013).
EXPORT_LIFETIME = timedelta(hours=24)
# Como empieza todo lo que cifra rclone. Asi se reconoce antes de escribir nada (API-R005).
ENCRYPTED_START = b"RCLONE\x00\x00"

# Lo que anaden el tar y el cifrado a lo que ocupa la copia. Mejor de mas: si no cabe, no se
# empieza (OPS-R004).
_TAR_BYTES_PER_MEMBER = 1024  # su cabecera, y el relleno hasta el bloque de 512
_TAR_END_BYTES = 20 * 512  # el final, completado hasta un registro entero
_CRYPT_BLOCK_BYTES = 64 * 1024
_CRYPT_BYTES_PER_BLOCK = 16
_CRYPT_HEADER_BYTES = 32


def export_file_name(backup: Backup, zone: tzinfo) -> str:
    """Con la fecha y la hora que se ven en la lista.

    Termina en `.bin` porque asi lo deja rclone al cifrarlo, y asi hay que dejarlo para abrirlo.
    """
    moment = backup.created_at.astimezone(zone).strftime("%Y-%m-%d-%H%M")
    return f"open-garage-{moment}.tar.bin"


def export_bytes(manifest: Manifest) -> int:
    """Lo que ocupara como mucho: la lista, la base de datos y cada contenido una sola vez."""
    members = len(set(manifest.files.values())) + 2
    tar = manifest.bytes + members * _TAR_BYTES_PER_MEMBER + _TAR_END_BYTES
    blocks = -(-tar // _CRYPT_BLOCK_BYTES)
    return _CRYPT_HEADER_BYTES + tar + blocks * _CRYPT_BYTES_PER_BLOCK


@dataclass(frozen=True)
class Export:
    """La ultima exportacion: de que copia es, lo que ocupa y cuando se termino."""

    backup: Backup
    bytes: int
    finished_at: datetime

    @property
    def expires_at(self) -> datetime:
        return self.finished_at + EXPORT_LIFETIME

    def is_expired(self, now: datetime) -> bool:
        return now >= self.expires_at


def looks_encrypted(start: bytes) -> bool:
    """Si empieza como un fichero cifrado por rclone. Si es de esta clave, solo lo dice rclone."""
    return start.startswith(ENCRYPTED_START)


def imported_manifest(original: Manifest, imported_at: datetime) -> Manifest:
    """La copia importada lleva la fecha de la importacion: caduca 2 dias despues.

    La de sus datos sigue en el nombre del fichero exportado.
    """
    return replace(original, backup=Backup(BackupOrigin.IMPORTED, imported_at))
