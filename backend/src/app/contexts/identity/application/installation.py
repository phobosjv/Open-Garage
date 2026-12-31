"""El nombre de la aplicacion y su logo (IDN-R017). Los ve cualquiera y los cambia el `admin`.

Leerlos no pide a nadie: se ven antes de entrar (IDN-R018).
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from app.contexts.identity.application.management import on_behalf_of
from app.contexts.identity.domain.installation import (
    MIN_FREE_BYTES,
    Installation,
    LogoNotFoundError,
)
from app.contexts.identity.ports.logo import LogoFiles
from app.contexts.identity.ports.repositories import IdentityTransaction
from app.shared.audit import AuditEntry
from app.shared.clock import Clock
from app.shared.errors import StorageFullError
from app.shared.principal import Principal, Role

_TARGET = "installation"


def _entry(action: str, actor: Principal, now: datetime) -> AuditEntry:
    """Sin taller: es de toda la instalacion."""
    return AuditEntry(action, _TARGET, actor.account_id, None, now)


class Branding:
    def __init__(
        self,
        write: IdentityTransaction,
        read: IdentityTransaction,
        files: LogoFiles,
        clock: Clock,
    ) -> None:
        self._write = write
        self._read = read
        self._files = files
        self._clock = clock

    def current(self) -> Installation:
        with self._read() as store:
            return store.installation.get()

    def locate_logo(self) -> Path:
        return self._locate(self.current().logo_path)

    def locate_icon(self) -> Path:
        return self._locate(self.current().icon_path)

    def rename(self, actor: Principal, name: str) -> Installation:
        actor.require_role(Role.ADMIN)
        now = self._clock()
        with on_behalf_of(actor, self._write) as store:
            before = store.installation.get()
            after = before.renamed_by(actor, name, now)
            # Repetir el nombre no se anota.
            if after != before:
                store.installation.update(after)
                store.audit.record(_entry("installation.renamed", actor, now))
        return after

    def put_logo(self, actor: Principal, content: bytes) -> Installation:
        """Pone el logo o sustituye al que hay. Si algo falla, sigue el que habia."""
        actor.require_role(Role.ADMIN)
        if self._files.free_bytes() - len(content) < MIN_FREE_BYTES:
            raise StorageFullError("el logo")
        saved = self._files.save(content)
        now = self._clock()
        try:
            with on_behalf_of(actor, self._write) as store:
                before = store.installation.get()
                after = before.with_logo_by(actor, saved.logo_path, saved.icon_path, now)
                store.installation.update(after)
                store.audit.record(_entry("installation.logo_set", actor, now))
        except Exception:
            self._discard(saved.logo_path, saved.icon_path)
            raise
        self._discard(before.logo_path, before.icon_path)
        return after

    def remove_logo(self, actor: Principal) -> None:
        """Para siempre, con su icono. No falla si no habia."""
        actor.require_role(Role.ADMIN)
        now = self._clock()
        with on_behalf_of(actor, self._write) as store:
            before = store.installation.get()
            if before.logo_path is not None:
                store.installation.update(before.without_logo_by(actor, now))
                store.audit.record(_entry("installation.logo_removed", actor, now))
        self._discard(before.logo_path, before.icon_path)

    def _locate(self, path: str | None) -> Path:
        if path is None:
            raise LogoNotFoundError
        return self._files.locate(path)

    def _discard(self, *paths: str | None) -> None:
        for path in paths:
            if path is not None:
                self._files.delete(path)
