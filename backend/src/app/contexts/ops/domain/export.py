"""Una exportacion: una copia entera, cifrada, para descargarla (OPS-R005, OPS-R013)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo

from app.contexts.ops.domain.backup import Backup, Manifest

# Se guarda solo la ultima, y a las 24 horas se borra (OPS-R013).
EXPORT_LIFETIME = timedelta(hours=24)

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
