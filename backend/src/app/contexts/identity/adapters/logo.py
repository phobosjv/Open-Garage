"""El logo de la aplicacion y su icono, en el almacen del disco (ADR-0026, IDN-R019)."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from PIL import Image

from app.contexts.identity.domain.installation import InvalidLogoError, check_logo_size
from app.contexts.identity.ports.logo import SavedLogo
from app.platform.filestore import FileStore
from app.shared.ids import new_id

_TRANSPARENT = (0, 0, 0, 0)


class LocalLogoFiles:
    """Con el tamano ya comprobado, abrir uno ocupa 1 MB como mucho.

    Por eso no hace falta abrirlos de uno en uno, como las fotos de los coches.
    """

    def __init__(self, store: FileStore) -> None:
        self._store = store

    def save(self, content: bytes) -> SavedLogo:
        logo = _only_the_image(content)
        saved = SavedLogo(self._new_path(), self._new_path())
        self._store.write(saved.logo_path, BytesIO(_png(logo)))
        try:
            self._store.write(saved.icon_path, BytesIO(_png(_icon_of(logo))))
        except Exception:
            self._store.delete(saved.logo_path)
            raise
        return saved

    def locate(self, relative_path: str) -> Path:
        return self._store.resolve(relative_path)

    def delete(self, relative_path: str) -> None:
        self._store.delete(relative_path)

    def free_bytes(self) -> int:
        return self._store.free_bytes()

    def _new_path(self) -> str:
        return self._store.relative_path_for(new_id(), "png")


def _only_the_image(content: bytes) -> Image.Image:
    """De lo que llego, solo queda la imagen: ni textos, ni fechas, ni perfil de color."""
    try:
        # Solo PNG: la web lo convierte antes de enviarlo.
        with Image.open(BytesIO(content), formats=["PNG"]) as original:
            check_logo_size(*original.size)
            # Un PNG animado. Se sabe sin abrir las imagenes.
            if getattr(original, "n_frames", 1) > 1:
                raise InvalidLogoError
            logo = original.convert("RGBA")
    except (Image.DecompressionBombError, OSError) as error:
        raise InvalidLogoError from error
    # `convert` copia los datos del original.
    logo.info.clear()
    return logo


def _icon_of(logo: Image.Image) -> Image.Image:
    """Cuadrado, con el logo entero en el centro y transparente alrededor."""
    side = max(logo.size)
    icon = Image.new("RGBA", (side, side), _TRANSPARENT)
    icon.paste(logo, ((side - logo.width) // 2, (side - logo.height) // 2))
    return icon


def _png(image: Image.Image) -> bytes:
    content = BytesIO()
    image.save(content, "PNG", optimize=True)
    return content.getvalue()
