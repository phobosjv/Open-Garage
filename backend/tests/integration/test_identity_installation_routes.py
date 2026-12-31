"""El nombre y el logo de la aplicacion, por HTTP (ADR-0026). Nombres e imagenes inventados."""

from __future__ import annotations

import asyncio
import io
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
import sqlalchemy as sa
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient
from httpx import Response
from identity_support import FakeClock
from PIL import Image

from app.config import Settings
from app.contexts.identity.adapters.installation_routes import receive_logo
from app.contexts.identity.domain.account import Account
from app.contexts.identity.domain.installation import LogoTooHeavyError

SignIn = Callable[..., TestClient]
NewBrowser = Callable[[], TestClient]
Saved = Callable[[], dict[str, list[sa.Row]]]
Json = dict[str, object]

INSTALLATION = "/api/v1/installation"
LOGO, ICON = f"{INSTALLATION}/logo", f"{INSTALLATION}/icon"
ORIGINAL = {"name": "Open Garage", "logo_url": None, "icon_url": None}
MEGABYTE = 1024**2
LOGO_MESSAGE = "El logo tiene que ser un PNG de como mucho 512 px de lado"
IMAGE_HEADERS = {
    "Content-Type": "image/png",
    "Content-Disposition": "inline",
    "Content-Security-Policy": "default-src 'none'",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "public, max-age=31536000, immutable",
}


def a_logo(colour: str = "red", size: tuple[int, int] = (400, 100), kind: str = "PNG") -> bytes:
    content = io.BytesIO()
    Image.new("RGBA" if kind == "PNG" else "RGB", size, colour).save(content, kind)
    return content.getvalue()


def _animated() -> bytes:
    content = io.BytesIO()
    frames = [Image.new("RGBA", (40, 10), colour) for colour in ("red", "blue")]
    frames[0].save(content, "PNG", save_all=True, append_images=frames[1:])
    return content.getvalue()


def _put(browser: TestClient, logo: bytes) -> Response:
    return browser.put(LOGO, content=logo, headers={"Content-Type": "image/png"})


def _error(response: Response) -> tuple[int, str, str, object]:
    error = response.json()["error"]
    return response.status_code, error["code"], error["message"], error["details"]


def _image(response: Response) -> tuple[str, tuple[int, int], str]:
    with Image.open(io.BytesIO(response.content)) as image:
        middle = image.convert("RGBA").getpixel((image.width // 2, image.height // 2))
        red, _, blue, _ = middle  # type: ignore[misc]
        return image.format or "", image.size, "red" if red > blue else "blue"


def _audited(saved: Saved) -> list[tuple[object, ...]]:
    rows = saved()["audit_log"]
    return [
        (row.action, row.target_id, row.actor_account_id, row.workshop_id)
        for row in sorted(rows, key=lambda row: row.occurred_at)
        if row.action.startswith("installation.")
    ]


def _on_disk(settings: Settings) -> list[Path]:
    return sorted(path for path in settings.storage_root.rglob("*") if path.is_file())


@pytest.fixture
def admin(signed_in: SignIn, ana: Account) -> TestClient:
    return signed_in(ana.username)


@pytest.fixture
def stranger(new_browser: NewBrowser) -> TestClient:
    """Sin sesion, como la pantalla de entrada."""
    return new_browser()


def test_new_installation_is_open_garage(stranger: TestClient) -> None:
    """AC-117."""
    answer = stranger.get(INSTALLATION)

    assert (answer.status_code, answer.json()) == (200, ORIGINAL)
    assert answer.headers["Cache-Control"] == "no-store"
    for image in (LOGO, ICON):
        assert _error(stranger.get(image)) == (404, "not_found", "No hay logo", {})


def test_admin_renames_it(
    admin: TestClient, stranger: TestClient, ana: Account, saved: Saved
) -> None:
    """AC-011 y AC-116: lo ve tambien quien no ha entrado. Repetirlo no se anota."""
    renamed = admin.patch(INSTALLATION, json={"name": " Talleres Ruiz "})
    again = admin.patch(INSTALLATION, json={"name": "Talleres Ruiz"})

    expected = ORIGINAL | {"name": "Talleres Ruiz"}
    assert [(answer.status_code, answer.json()) for answer in (renamed, again)] == [
        (200, expected)
    ] * 2
    assert stranger.get(INSTALLATION).json() == expected
    assert _audited(saved) == [("installation.renamed", "installation", ana.id, None)]


@pytest.mark.parametrize(
    "body",
    [{"name": ""}, {"name": "a" * 41}, {"name": "Talleres\nRuiz"}, {"name": None}, {}],
    ids=["empty", "41", "newline", "null", "missing"],
)
def test_invalid_name_keeps_the_previous_one(admin: TestClient, saved: Saved, body: Json) -> None:
    """AC-221."""
    admin.patch(INSTALLATION, json={"name": "Talleres Ruiz"})
    before = saved()

    rejected = admin.patch(INSTALLATION, json=body)

    status, code, _, details = _error(rejected)
    assert (status, code, details) == (422, "validation_error", {"fields": ["body.name"]})
    assert admin.get(INSTALLATION).json()["name"] == "Talleres Ruiz"
    assert saved() == before


def test_admin_sets_and_removes_the_logo(
    admin: TestClient,
    stranger: TestClient,
    ana: Account,
    saved: Saved,
    settings: Settings,
    clock: FakeClock,
) -> None:
    """AC-012: el logo y el icono se descargan sin sesion."""
    put = _put(admin, a_logo())

    changed = put.json()
    version = changed["logo_url"].removeprefix(f"{LOGO}?v=")
    assert put.status_code == 200
    assert changed == ORIGINAL | {
        "logo_url": f"{LOGO}?v={version}",
        "icon_url": f"{ICON}?v={version}",
    }
    assert len(version) == 8
    assert stranger.get(INSTALLATION).json() == changed
    logo, icon = stranger.get(changed["logo_url"]), stranger.get(changed["icon_url"])
    for image in (logo, icon):
        assert image.status_code == 200
        assert {name: image.headers[name] for name in IMAGE_HEADERS} == IMAGE_HEADERS
    assert (_image(logo), _image(icon)) == (("PNG", (400, 100), "red"), ("PNG", (400, 400), "red"))
    assert len(_on_disk(settings)) == 2
    clock.advance(minutes=1)

    removed = admin.delete(LOGO)

    assert removed.status_code == 204
    assert stranger.get(INSTALLATION).json() == ORIGINAL
    assert [stranger.get(changed[url]).status_code for url in ("logo_url", "icon_url")] == [404] * 2
    assert _on_disk(settings) == []
    assert admin.delete(LOGO).status_code == 204
    assert _audited(saved) == [
        ("installation.logo_set", "installation", ana.id, None),
        ("installation.logo_removed", "installation", ana.id, None),
    ]


def test_new_logo_replaces_the_previous_one(
    admin: TestClient, stranger: TestClient, settings: Settings
) -> None:
    """AC-115."""
    first = _put(admin, a_logo("red")).json()
    previous = _on_disk(settings)

    second = _put(admin, a_logo("blue", (100, 400))).json()

    assert (first["logo_url"], first["icon_url"]) != (second["logo_url"], second["icon_url"])
    assert _image(stranger.get(second["logo_url"])) == ("PNG", (100, 400), "blue")
    assert _image(stranger.get(second["icon_url"])) == ("PNG", (400, 400), "blue")
    assert len(_on_disk(settings)) == 2
    assert not any(path.exists() for path in previous)


@pytest.fixture
def others(
    signed_in: SignIn, add_account: Callable[..., Account], paco: Account
) -> list[TestClient]:
    """El responsable de un taller y una cuenta `user` del mismo."""
    add_account(paco.workshop_id, "lola")
    return [signed_in("paco"), signed_in("lola")]


def test_only_the_admin_changes_it(
    admin: TestClient,
    others: list[TestClient],
    stranger: TestClient,
    saved: Saved,
    settings: Settings,
) -> None:
    """AC-218: la imagen no se llega a leer. Si se leyera, responderia 413 o 422."""
    _put(admin, a_logo())
    before = saved(), _on_disk(settings)

    for browser, status in ((others[0], 403), (others[1], 403), (stranger, 401)):
        answers = [
            browser.patch(INSTALLATION, json={"name": "Otro nombre"}),
            _put(browser, a_logo("blue")),
            _put(browser, b"no es un logo"),
            _put(browser, b"x" * 2 * MEGABYTE),
            browser.delete(LOGO),
        ]
        assert [answer.status_code for answer in answers] == [status] * 5
    assert (saved(), _on_disk(settings)) == before


@pytest.mark.parametrize(
    "logo",
    [
        a_logo(kind="JPEG"),
        a_logo(size=(513, 100)),
        _animated(),
        a_logo()[:200],
        b"",
        b'<svg xmlns="http://www.w3.org/2000/svg"/>',
    ],
    ids=["jpg", "513", "animated", "broken", "empty", "svg"],
)
def test_invalid_logo_keeps_the_previous_one(
    admin: TestClient, saved: Saved, settings: Settings, logo: bytes
) -> None:
    """AC-219."""
    _put(admin, a_logo())
    before = saved(), _on_disk(settings)

    rejected = _put(admin, logo)

    assert _error(rejected) == (422, "validation_error", LOGO_MESSAGE, {"fields": ["body"]})
    assert (saved(), _on_disk(settings)) == before


@pytest.mark.parametrize("announced", [True, False])
def test_heavy_logo_is_refused(admin: TestClient, settings: Settings, announced: bool) -> None:
    """AC-219: diga o no la peticion cuanto ocupa."""

    def body() -> Iterator[bytes]:
        for _ in range(3 * MEGABYTE // 1000):
            yield b"x" * 1000

    headers = {"Content-Length": str(3 * MEGABYTE // 1000 * 1000)} if announced else {}
    refused = admin.put(LOGO, content=body(), headers=headers)

    message = "El logo ocupa demasiado. Prueba con una imagen más sencilla"
    assert _error(refused) == (413, "file_too_large", message, {"max_upload_mb": 1})
    assert _on_disk(settings) == []


def test_logo_of_exactly_one_megabyte(admin: TestClient) -> None:
    """El limite entra. Lo que sobra tras la imagen se descarta."""
    logo = a_logo()

    assert _put(admin, logo.ljust(MEGABYTE, b"\0")).status_code == 200
    assert _put(admin, logo.ljust(MEGABYTE + 1, b"\0")).status_code == 413


def test_heavy_logo_is_not_read_to_the_end() -> None:
    """Un envio que no se acaba nunca se corta al pasar del limite."""
    pieces = []

    async def endless() -> Json:
        pieces.append(MEGABYTE // 4)
        return {"type": "http.request", "body": b"x" * pieces[-1], "more_body": True}

    with pytest.raises(LogoTooHeavyError):
        asyncio.run(receive_logo(Request({"type": "http"}, endless)))

    assert sum(pieces) == MEGABYTE + MEGABYTE // 4


def test_cancelled_upload_is_not_a_failure_of_the_app() -> None:
    async def gone() -> Json:
        return {"type": "http.disconnect"}

    with pytest.raises(RequestValidationError):
        asyncio.run(receive_logo(Request({"type": "http"}, gone)))


def test_open_routes_say_nothing_of_anyone(
    admin: TestClient, stranger: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    """IDN-R018: lo mismo con sesion que sin ella, y sin abrir ninguna."""
    admin.patch(INSTALLATION, json={"name": "Talleres Ruiz"})
    changed = _put(admin, a_logo()).json()

    for path in (INSTALLATION, changed["logo_url"], changed["icon_url"]):
        seen = stranger.get(path)
        assert "set-cookie" not in seen.headers
        assert seen.content == admin.get(path).content
    assert set(stranger.get(INSTALLATION).json()) == {"name", "logo_url", "icon_url"}
    assert "/api/v1/installation/logo" in capsys.readouterr().out
