"""La foto de portada de los coches del taller (VEH-R009)."""

from __future__ import annotations

from pathlib import Path

from app.contexts.vehicles.application.units import UnitWithModel, existing_unit, with_model
from app.contexts.vehicles.domain.photo import MIN_FREE_BYTES, PhotoNotFoundError
from app.contexts.vehicles.ports.photos import VehiclePhotos
from app.contexts.vehicles.ports.repositories import VehiclesTransaction
from app.shared.errors import StorageFullError
from app.shared.principal import Principal


class Photos:
    def __init__(
        self, write: VehiclesTransaction, read: VehiclesTransaction, files: VehiclePhotos
    ) -> None:
        self._write = write
        self._read = read
        self._files = files

    def locate(self, actor: Principal, unit_id: str) -> Path:
        with self._read() as store:
            path = existing_unit(store, actor, unit_id).photo_path
        if path is None:
            raise PhotoNotFoundError
        return self._files.locate(path)

    def put(self, actor: Principal, unit_id: str, content: bytes) -> UnitWithModel:
        """Pone la foto o sustituye a la que hay. Si algo falla, el coche conserva la suya."""
        with self._read() as store:
            existing_unit(store, actor, unit_id)
        if self._files.free_bytes() - len(content) < MIN_FREE_BYTES:
            raise StorageFullError("la foto")
        path = self._files.save(content)
        try:
            previous, changed = self._note(actor, unit_id, path)
        except Exception:
            self._files.delete(path)
            raise
        self._discard(previous)
        return changed

    def remove(self, actor: Principal, unit_id: str) -> None:
        """Para siempre. No falla si no tenia."""
        previous, _ = self._note(actor, unit_id, None)
        self._discard(previous)

    def _note(
        self, actor: Principal, unit_id: str, path: str | None
    ) -> tuple[str | None, UnitWithModel]:
        """Devuelve tambien la que tenia. Se lee al escribir, por si otra persona la cambia."""
        with self._write() as store:
            before = existing_unit(store, actor, unit_id)
            after = before.with_photo(path)
            store.units.update(after)
            changed = with_model(store, after)
        return before.photo_path, changed

    def _discard(self, path: str | None) -> None:
        if path is not None:
            self._files.delete(path)
