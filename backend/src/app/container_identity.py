"""Composicion del nombre y el logo de la aplicacion, de `identity` (ARCH-R005).

Va aparte porque container.py no cabia en 400 lineas. Container la hereda: sigue habiendo uno solo.
"""

from __future__ import annotations

from functools import cached_property

from app.contexts.identity.adapters.logo import LocalLogoFiles
from app.contexts.identity.application.installation import Branding
from app.contexts.identity.ports.logo import LogoFiles
from app.contexts.identity.ports.repositories import IdentityTransaction
from app.platform.filestore import FileStore
from app.shared.clock import Clock


class IdentityProviders:
    clock: Clock

    @property
    def identity_transaction(self) -> IdentityTransaction:
        """Lo da Container, como los demas de `identity`."""
        raise NotImplementedError

    @property
    def identity_reading(self) -> IdentityTransaction:
        """Lo da Container."""
        raise NotImplementedError

    @property
    def file_store(self) -> FileStore:
        """Lo da Container: el mismo almacen de los documentos y las fotos."""
        raise NotImplementedError

    @cached_property
    def branding(self) -> Branding:
        return Branding(
            write=self.identity_transaction,
            read=self.identity_reading,
            files=self.logo_files,
            clock=self.clock,
        )

    @cached_property
    def logo_files(self) -> LogoFiles:
        return LocalLogoFiles(self.file_store)
