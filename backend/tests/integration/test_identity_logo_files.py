"""El logo en el disco, cuando algo falla y al actualizar (IDN-R019). Son dibujos inventados."""

from __future__ import annotations

import io
import sqlite3
import struct
import zlib
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from PIL import Image, ImageCms, ImageFile, PngImagePlugin

from app.config import Settings
from app.container import Container
from app.contexts.identity.domain.account import Account
from app.contexts.identity.domain.installation import InvalidLogoError
from app.contexts.identity.ports.logo import LogoFiles, SavedLogo
from app.platform.db import unit_of_work
from app.platform.filestore import FileStore
from app.platform.migrations import ALEMBIC_DIR, migrate
from app.shared.errors import StorageFullError
from app.shared.principal import Principal, Role

Saved = Callable[[], dict[str, list[sa.Row]]]
Rgba = tuple[int, int, int, int]

RED, CLEAR = (200, 30, 30, 255), (0, 0, 0, 0)
GIB = 1024**3


def a_logo(size: tuple[int, int] = (400, 100), mode: str = "RGBA", **options: object) -> bytes:
    """La mitad izquierda roja y la derecha transparente: se nota si se deforma o se gira."""
    drawing = Image.new("RGBA", size, CLEAR)
    drawing.paste(RED, (0, 0, size[0] // 2, size[1]))
    content = io.BytesIO()
    drawing.convert(mode).save(content, "PNG", **options)
    return content.getvalue()


def _claiming(width: int, height: int) -> bytes:
    """Un PNG de pocos bytes que dice medir eso. Abrirlo entero ocuparia `width * height * 4`."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        crc = struct.pack(">I", zlib.crc32(kind + data))
        return struct.pack(">I", len(data)) + kind + data + crc

    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    image = chunk(b"IDAT", zlib.compress(b"\0" * 1000)) + chunk(b"IEND", b"")
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + image


def _chunks(png: bytes) -> list[bytes]:
    found, position = [], 8
    while position < len(png):
        (length,) = struct.unpack(">I", png[position : position + 4])
        found.append(png[position + 4 : position + 8])
        position += length + 12
    return found


def _pixels(png: bytes) -> tuple[str, tuple[int, int], bytes]:
    with Image.open(io.BytesIO(png)) as image:
        return image.format or "", image.size, image.convert("RGBA").tobytes()


def _read(files: LogoFiles, path: str) -> bytes:
    return files.locate(path).read_bytes()


def _on_disk(settings: Settings) -> list[Path]:
    return sorted(path for path in settings.storage_root.rglob("*") if path.is_file())


@pytest.fixture
def files(container: Container) -> LogoFiles:
    return container.logo_files


@pytest.fixture
def admin(ana: Account) -> Principal:
    return Principal(ana.id, ana.workshop_id, Role.ADMIN)


@pytest.mark.parametrize(
    ("size", "place"), [((400, 100), (0, 150)), ((100, 400), (150, 0)), ((512, 512), (0, 0))]
)
def test_logo_keeps_its_shape_and_its_icon_is_square(
    files: LogoFiles, size: tuple[int, int], place: tuple[int, int]
) -> None:
    """AC-012: el icono, con el logo entero en el centro y transparente alrededor."""
    saved = files.save(a_logo(size))

    logo, icon = _read(files, saved.logo_path), _read(files, saved.icon_path)
    side = max(size)
    expected = Image.new("RGBA", (side, side), CLEAR)
    expected.paste(Image.open(io.BytesIO(a_logo(size))), place)
    assert _pixels(logo) == _pixels(a_logo(size))
    assert _pixels(icon) == ("PNG", (side, side), expected.tobytes())


def test_logo_keeps_nothing_but_the_image(files: LogoFiles) -> None:
    """AC-114: ni textos, ni fechas, ni perfil de color."""
    extra = PngImagePlugin.PngInfo()
    extra.add_text("Author", "Persona inventada")
    extra.add_itxt("Comment", "Hecho en el taller", zip=True)
    extra.add(b"tIME", struct.pack(">HBBBBB", 2026, 12, 31, 10, 0, 0))
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    sent = a_logo(pnginfo=extra, icc_profile=profile, dpi=(300, 300))
    assert {b"tEXt", b"iTXt", b"tIME", b"iCCP", b"pHYs"} <= set(_chunks(sent))

    saved = files.save(sent)

    for path in (saved.logo_path, saved.icon_path):
        assert set(_chunks(_read(files, path))) == {b"IHDR", b"IDAT", b"IEND"}
    assert _pixels(_read(files, saved.logo_path)) == _pixels(sent)


@pytest.mark.parametrize("mode", ["RGB", "P", "L", "LA", "I;16"])
def test_any_kind_of_png_is_admitted(files: LogoFiles, mode: str) -> None:
    """La web siempre envia color con transparencia, pero el servidor no depende de ello."""
    saved = files.save(a_logo((40, 10), mode))

    with Image.open(files.locate(saved.logo_path)) as logo:
        assert (logo.format, logo.mode, logo.size) == ("PNG", "RGBA", (40, 10))


def _animated() -> bytes:
    content = io.BytesIO()
    frames = [Image.new("RGBA", (40, 10), colour) for colour in (RED, CLEAR)]
    frames[0].save(content, "PNG", save_all=True, append_images=frames[1:])
    return content.getvalue()


def _jpg() -> bytes:
    content = io.BytesIO()
    Image.new("RGB", (40, 10), RED[:3]).save(content, "JPEG")
    return content.getvalue()


@pytest.mark.parametrize(
    "content",
    [_jpg(), a_logo((513, 100)), a_logo((100, 513)), _animated(), a_logo()[:200], b"", b"<svg/>"],
    ids=["jpg", "513_wide", "513_tall", "animated", "broken", "empty", "svg"],
)
def test_invalid_logo_leaves_nothing(files: LogoFiles, settings: Settings, content: bytes) -> None:
    """AC-219."""
    with pytest.raises(InvalidLogoError):
        files.save(content)

    assert _on_disk(settings) == []


@pytest.mark.parametrize("size", [(30_000, 30_000), (4_096, 4_096)])
def test_huge_png_is_not_opened(
    files: LogoFiles, settings: Settings, monkeypatch: pytest.MonkeyPatch, size: tuple[int, int]
) -> None:
    """AC-220: se rechaza por lo que dice medir, sin llegar a abrir la imagen."""
    opened: list[object] = []
    monkeypatch.setattr(ImageFile.ImageFile, "load", lambda image: opened.append(image))
    content = _claiming(*size)
    assert len(content) < 1024

    with pytest.raises(InvalidLogoError):
        files.save(content)

    assert opened == []
    assert _on_disk(settings) == []


def test_each_logo_gets_new_names_that_say_nothing(files: LogoFiles) -> None:
    first, second = files.save(a_logo()), files.save(a_logo())

    paths = [first.logo_path, first.icon_path, second.logo_path, second.icon_path]
    assert len(set(paths)) == 4
    for path in paths:
        folders, name = path.rsplit("/", 1)
        assert folders == f"{name[:2]}/{name[2:4]}"
        assert name.endswith(".png") and "logo" not in name and "icon" not in name


def test_failed_icon_leaves_no_logo(
    files: LogoFiles, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    write = FileStore.write

    def full_disk(store: FileStore, path: str, content: io.BytesIO) -> None:
        if _on_disk(settings):
            raise OSError("Disco lleno")
        write(store, path, content)

    monkeypatch.setattr(FileStore, "write", full_disk)

    with pytest.raises(OSError, match="Disco lleno"):
        files.save(a_logo())

    assert _on_disk(settings) == []


def test_deleting_twice_does_not_fail(files: LogoFiles) -> None:
    saved = files.save(a_logo())

    for _ in range(2):
        files.delete(saved.logo_path)

    assert not files.locate(saved.logo_path).exists()


def _break(container: Container, action: str) -> None:
    with unit_of_work(container.session_factory) as session:
        trigger = f"CREATE TRIGGER averia BEFORE {action} BEGIN SELECT RAISE(ABORT, 'averia'); END"
        session.execute(sa.text(trigger))


def test_failed_change_keeps_the_previous_logo(
    app_container: Container, settings: Settings, admin: Principal, saved: Saved
) -> None:
    """AC-219: ni se pierde el que habia, ni sobra el nuevo."""
    branding = app_container.branding
    branding.put_logo(admin, a_logo())
    _break(app_container, "INSERT ON audit_log")
    before = saved(), _on_disk(settings)

    with pytest.raises(sa.exc.IntegrityError):
        branding.put_logo(admin, a_logo((40, 10)))
    with pytest.raises(sa.exc.IntegrityError):
        branding.remove_logo(admin)

    assert (saved(), _on_disk(settings)) == before


def test_logo_does_not_fill_the_disk(
    app_container: Container,
    settings: Settings,
    admin: Principal,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Deben quedar 2 GB libres, como con las fotos y los documentos."""
    logo = a_logo()
    monkeypatch.setattr(FileStore, "free_bytes", lambda _: 2 * GIB + len(logo) - 1)

    with pytest.raises(StorageFullError, match="No queda espacio para guardar el logo"):
        app_container.branding.put_logo(admin, logo)

    assert _on_disk(settings) == []
    monkeypatch.setattr(FileStore, "free_bytes", lambda _: 2 * GIB + len(logo))
    assert app_container.branding.put_logo(admin, logo).logo_path


def test_database_refuses_a_logo_without_icon(container: Container) -> None:
    """IDN-R019: van siempre juntos, y hay una sola instalacion."""
    changes = [
        "UPDATE installation SET logo_path = 'aa/bb/logo.png'",
        "INSERT INTO installation VALUES (2, 'Otra', NULL, NULL, '2026-12-31 10:00:00')",
    ]
    for change in changes:
        with pytest.raises(sa.exc.IntegrityError), unit_of_work(container.session_factory) as db:
            db.execute(sa.text(change))


def test_update_names_it_open_garage_and_can_be_undone(settings: Settings) -> None:
    """AC-117: la instalacion que ya habia empieza con el nombre de partida, sin logo."""
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    config.set_main_option("sqlalchemy.url", settings.database_url)
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    command.upgrade(config, "0013")
    structure = "SELECT name, sql FROM sqlite_master ORDER BY 1"
    with closing(sqlite3.connect(settings.database_path)) as db:
        before = db.execute(structure).fetchall()

    migrate(settings)
    with closing(sqlite3.connect(settings.database_path)) as db:
        found = db.execute("SELECT id, name, logo_path, icon_path FROM installation").fetchall()
        assert found == [(1, "Open Garage", None, None)]
    command.downgrade(config, "0013")

    with closing(sqlite3.connect(settings.database_path)) as db:
        assert db.execute(structure).fetchall() == before


def test_saved_logo_is_relative_to_the_store(files: LogoFiles, settings: Settings) -> None:
    """DATA-R003: mover el almacen no obliga a cambiar nada."""
    saved = files.save(a_logo())

    assert isinstance(saved, SavedLogo)
    for path in (saved.logo_path, saved.icon_path):
        assert not Path(path).is_absolute()
        assert files.locate(path) == (settings.storage_root / path).resolve()
