"""Las fotos de portada, en el almacen del disco (ADR-0003, VEH-R010)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path

from PIL import ExifTags, Image, ImageCms, ImageOps

from app.contexts.vehicles.domain.photo import (
    TooManyPixelsError,
    UnreadablePhotoError,
    reduced_size,
)
from app.platform.filestore import FileStore
from app.shared.ids import new_id

_QUALITY = 80
# El movil no gira la foto: apunta como estaba. `ImageOps.exif_transpose` la endereza tambien, pero
# reescribe los demas datos del movil, y falla si estan danados.
_UPRIGHT = 1
_TURNS = {
    2: Image.Transpose.FLIP_LEFT_RIGHT,
    3: Image.Transpose.ROTATE_180,
    4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE,
    6: Image.Transpose.ROTATE_270,
    7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_90,
}
_SIDEWAYS = {5, 6, 7, 8}


class LocalVehiclePhotos:
    def __init__(self, store: FileStore) -> None:
        self._store = store
        # Abrir una foto llega a ocupar 100 MB. De una en una, y siempre en el mismo hilo: cada hilo
        # que las abre se queda despues con parte de esa memoria.
        self._worker = ThreadPoolExecutor(max_workers=1)

    def save(self, content: bytes) -> str:
        """El nombre no dice de que coche es (DATA-R002)."""
        photo = self._worker.submit(_reduced, content).result()
        path = self._store.relative_path_for(new_id(), "jpg")
        self._store.write(path, BytesIO(photo))
        return path

    def locate(self, relative_path: str) -> Path:
        return self._store.resolve(relative_path)

    def delete(self, relative_path: str) -> None:
        self._store.delete(relative_path)

    def free_bytes(self) -> int:
        return self._store.free_bytes()


def _reduced(content: bytes) -> bytes:
    """Se vuelve a guardar entera: de lo que llego, solo queda la imagen."""
    try:
        # Solo JPG: un PNG o un WebP de pocos KB pueden ocupar cientos de MB al abrirlos.
        with Image.open(BytesIO(content), formats=["JPEG"]) as original:
            orientation = original.getexif().get(ExifTags.Base.Orientation, _UPRIGHT)
            width, height = original.size
            size = reduced_size(*(height, width) if orientation in _SIDEWAYS else (width, height))
            # La abre ya a menor escala, con mucha menos memoria.
            original.draft("RGB", size)
            turn = _TURNS.get(orientation)
            upright = original if turn is None else original.transpose(turn)
            photo = _in_srgb(ImageOps.fit(upright, size, Image.Resampling.LANCZOS))
    except Image.DecompressionBombError as error:
        raise TooManyPixelsError from error
    except OSError as error:
        raise UnreadablePhotoError from error
    # Pillow conserva por su cuenta el comentario del original.
    photo.info.clear()
    reduced = BytesIO()
    photo.save(reduced, "JPEG", quality=_QUALITY, optimize=True)
    return reduced.getvalue()


def _in_srgb(photo: Image.Image) -> Image.Image:
    """Los moviles usan otra gama de color. Sin convertirla, la foto se veria apagada."""
    profile = photo.info.get("icc_profile")
    if not profile:
        return photo.convert("RGB")
    converted: Image.Image | None
    try:
        srgb = ImageCms.createProfile("sRGB")
        converted = ImageCms.profileToProfile(photo, BytesIO(profile), srgb, outputMode="RGB")
    except ImageCms.PyCMSError:
        # El perfil no se entiende: se ve como si no lo tuviera.
        converted = None
    return photo.convert("RGB") if converted is None else converted
