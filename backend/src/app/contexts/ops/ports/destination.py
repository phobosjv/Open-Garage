"""Los datos de acceso del destino, en secretos/ (OPS-R007, ADR-0025)."""

from __future__ import annotations

from typing import Protocol

from app.contexts.ops.domain.destination import RemoteSettings


class DestinationSettings(Protocol):
    """Fuera de la base de datos, de las copias y de los registros. Ninguna respuesta los lleva."""

    def save_new(self, settings: RemoteSettings) -> None:
        """Los de un destino que se va a probar. Sustituyen a otros que se estuvieran probando."""

    def discard_new(self) -> None:
        """Solo los que se iban a probar: los del destino que hay siguen."""

    def remove(self) -> None:
        """Los del destino que hay y los del que se prueba."""
