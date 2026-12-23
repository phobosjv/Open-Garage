"""La foto de portada de cada coche, por HTTP. Coches y fotos son inventados (TEST-R006)."""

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
from PIL import Image

from app.config import Settings
from app.contexts.identity.domain.account import Account
from app.contexts.vehicles.adapters.photo_routes import receive_photo
from app.contexts.vehicles.domain.photo import PhotoTooHeavyError

pytestmark = pytest.mark.usefixtures("no_initial_models")

SignIn = Callable[..., TestClient]
Saved = Callable[[], dict[str, list[sa.Row]]]
Json = dict[str, object]

VEHICLES = "/api/v1/vehicles"
MEGABYTE = 1024**2


def a_photo(colour: str = "red", size: tuple[int, int] = (400, 300), kind: str = "JPEG") -> bytes:
    content = io.BytesIO()
    Image.new("RGB", size, colour).save(content, kind)
    return content.getvalue()


@pytest.fixture
def admin(signed_in: SignIn, ana: Account) -> TestClient:
    return signed_in(ana.username)


@pytest.fixture
def lola(signed_in: SignIn, add_account: Callable[..., Account], paco: Account) -> TestClient:
    """Una cuenta `user`. El responsable de su taller es Paco."""
    add_account(paco.workshop_id, "lola")
    return signed_in("lola")


@pytest.fixture
def car(lola: TestClient) -> Json:
    return _new_car(lola)


def _new_car(browser: TestClient) -> Json:
    model = {"kind": "car", "brand": "SEAT", "name": "Ibiza", "year_from": 1999, "fuel": "diesel"}
    created = browser.post("/api/v1/vehicle-models", json=model | {"engine_code": "ALH"})
    known = browser.get("/api/v1/vehicle-models").json()["items"][0]["id"]
    assert created.status_code in (201, 409)
    body = {"alias": "El de Lola", "model_id": known, "plate": "0000BBB"}
    car: Json = browser.post(VEHICLES, json=body).json()
    return car


def _photo_of(car: Json) -> str:
    return f"{VEHICLES}/{car['id']}/photo"


def _put(browser: TestClient, car: Json, photo: bytes) -> Response:
    return browser.put(_photo_of(car), content=photo, headers={"Content-Type": "image/jpeg"})


def _on_disk(settings: Settings) -> list[Path]:
    return [path for path in settings.storage_root.rglob("*") if path.is_file()]


def _colour(photo: Response) -> str:
    with Image.open(io.BytesIO(photo.content)) as image:
        red, _, blue = image.convert("RGB").getpixel((5, 5))  # type: ignore[misc]
    return "red" if red > blue else "blue"


def _error(response: Response) -> tuple[int, str, str, object]:
    error = response.json()["error"]
    return response.status_code, error["code"], error["message"], error["details"]


def test_new_car_has_no_photo(lola: TestClient, car: Json) -> None:
    """AC-119: quitar la que no hay no falla."""
    assert car["photo_url"] is None
    expected = (404, "not_found", "El coche no tiene foto", {})
    assert _error(lola.get(_photo_of(car))) == expected
    assert lola.delete(_photo_of(car)).status_code == 204
    assert lola.get(f"{VEHICLES}/{car['id']}").json() == car


def test_photo_is_shown_with_its_car(lola: TestClient, car: Json) -> None:
    """AC-015."""
    put = _put(lola, car, a_photo(size=(4000, 3000)))

    changed = put.json()
    assert put.status_code == 200
    assert changed == car | {"photo_url": changed["photo_url"]}
    assert changed["photo_url"].startswith(f"{_photo_of(car)}?v=")
    assert lola.get(VEHICLES).json()["items"] == [changed]
    photo = lola.get(changed["photo_url"])
    assert photo.status_code == 200
    assert {name: photo.headers[name] for name in EXPECTED_HEADERS} == EXPECTED_HEADERS
    with Image.open(io.BytesIO(photo.content)) as image:
        assert (image.format, image.size) == ("JPEG", (1200, 900))


EXPECTED_HEADERS = {
    "Content-Type": "image/jpeg",
    "Content-Disposition": "inline",
    "Content-Security-Policy": "default-src 'none'",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "private, max-age=31536000, immutable",
}


def test_anyone_in_the_workshop_changes_and_removes_it(
    lola: TestClient, signed_in: SignIn, car: Json, settings: Settings
) -> None:
    """AC-016: la puso el responsable y la cambia una cuenta `user`."""
    first = _put(signed_in("paco"), car, a_photo("red")).json()["photo_url"]
    [first_file] = _on_disk(settings)

    second = _put(lola, car, a_photo("blue")).json()["photo_url"]

    assert first != second
    assert _colour(lola.get(second)) == "blue"
    assert len(_on_disk(settings)) == 1
    assert not first_file.exists()
    assert lola.delete(_photo_of(car)).status_code == 204
    assert lola.get(f"{VEHICLES}/{car['id']}").json() == car
    assert lola.get(second).status_code == 404
    assert _on_disk(settings) == []


def test_photo_follows_the_car(
    lola: TestClient, signed_in: SignIn, car: Json, settings: Settings
) -> None:
    """AC-017. En uno archivado tambien se puede cambiar."""
    address, url = f"{VEHICLES}/{car['id']}", _put(lola, car, a_photo()).json()["photo_url"]

    for change in ({"alias": "Otro"}, {"is_archived": True}, {"is_archived": False}):
        assert lola.patch(address, json=change).json()["photo_url"] == url
    lola.patch(address, json={"is_archived": True})
    assert _colour(lola.get(_put(lola, car, a_photo("blue")).json()["photo_url"])) == "blue"

    assert signed_in("paco").delete(address).status_code == 204
    assert _on_disk(settings) == []


@pytest.mark.parametrize(
    ("photo", "message"),
    [
        (b"", "La foto debe ser un JPG que se pueda abrir"),
        (a_photo(kind="PNG"), "La foto debe ser un JPG que se pueda abrir"),
        (a_photo()[:300], "La foto debe ser un JPG que se pueda abrir"),
        (a_photo(size=(300, 300)), "Recorta la foto en proporción 4:3, en horizontal"),
        (
            a_photo(size=(4104, 3078)),
            "La foto es demasiado grande. Redúcela a 4.100 píxeles de lado como mucho",
        ),
    ],
)
def test_refused_photo_leaves_the_one_it_had(
    lola: TestClient, car: Json, settings: Settings, saved: Saved, photo: bytes, message: str
) -> None:
    """AC-216."""
    _put(lola, car, a_photo())
    before = saved(), _on_disk(settings)

    refused = _put(lola, car, photo)

    assert _error(refused) == (422, "validation_error", message, {"fields": ["body"]})
    assert (saved(), _on_disk(settings)) == before


@pytest.mark.parametrize("announced", [True, False])
def test_heavy_photo_is_refused(
    lola: TestClient, car: Json, settings: Settings, announced: bool
) -> None:
    """AC-217: diga o no la peticion cuanto ocupa."""

    def body() -> Iterator[bytes]:
        for _ in range(3 * MEGABYTE // 1000):
            yield b"x" * 1000

    headers = {"Content-Length": str(3 * MEGABYTE // 1000 * 1000)} if announced else {}
    refused = lola.put(_photo_of(car), content=body(), headers=headers)

    expected = (413, "file_too_large", "La foto supera el máximo de 1 MB", {"max_upload_mb": 1})
    assert _error(refused) == expected
    assert _on_disk(settings) == []


def test_heavy_photo_is_not_read_to_the_end() -> None:
    """AC-217: un envio que no se acaba nunca se corta al pasar del limite."""
    pieces = []

    async def endless() -> Json:
        pieces.append(MEGABYTE // 4)
        return {"type": "http.request", "body": b"x" * pieces[-1], "more_body": True}

    with pytest.raises(PhotoTooHeavyError):
        asyncio.run(receive_photo(Request({"type": "http"}, endless)))

    assert sum(pieces) == MEGABYTE + MEGABYTE // 4


def test_cancelled_upload_is_not_a_failure_of_the_app() -> None:
    async def gone() -> Json:
        return {"type": "http.disconnect"}

    with pytest.raises(RequestValidationError):
        asyncio.run(receive_photo(Request({"type": "http"}, gone)))


def test_photo_of_exactly_one_megabyte(lola: TestClient, car: Json) -> None:
    """AC-217: el limite entra. Lo que sobra tras la imagen se descarta."""
    photo = a_photo()

    assert _put(lola, car, photo.ljust(MEGABYTE, b"\0")).status_code == 200
    assert _put(lola, car, photo.ljust(MEGABYTE + 1, b"\0")).status_code == 413


def test_photo_of_another_workshop_does_not_exist(
    admin: TestClient,
    lola: TestClient,
    signed_in: SignIn,
    new_browser: Callable[[], TestClient],
    settings: Settings,
    saved: Saved,
) -> None:
    """AC-218: en los dos sentidos, y con la misma respuesta que un coche inventado."""
    owner = signed_in("paco")
    cars = {admin: _new_car(admin), lola: _new_car(lola)}
    urls = {
        browser: _put(browser, own, a_photo()).json()["photo_url"] for browser, own in cars.items()
    }
    before = saved(), _on_disk(settings)

    for browser, victim in ((lola, admin), (owner, admin), (admin, lola)):
        unknown = {"id": "no-existe"}
        for car in (cars[victim], unknown):
            answers = [
                browser.get(_photo_of(car)),
                _put(browser, car, a_photo("blue")),
                # El coche se comprueba antes de abrir la imagen.
                _put(browser, car, b"no es una foto"),
                browser.delete(_photo_of(car)),
            ]
            expected = (404, "not_found", "No se encontró el coche", {})
            assert [_error(answer) for answer in answers] == [expected] * 4
        assert browser.get(urls[victim]).status_code == 404
    stranger = new_browser()
    assert stranger.get(urls[lola]).status_code == 401
    assert _put(stranger, cars[lola], b"x" * 2 * MEGABYTE).status_code == 401
    assert stranger.delete(_photo_of(cars[lola])).status_code == 401
    assert (saved(), _on_disk(settings)) == before


def test_photo_leaves_no_trace(
    lola: TestClient,
    car: Json,
    settings: Settings,
    saved: Saved,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-221."""
    audited = saved()["audit_log"]
    url = _put(lola, car, a_photo()).json()["photo_url"]
    [file] = _on_disk(settings)
    lola.get(url)
    _put(lola, car, b"no es una foto")
    lola.delete(_photo_of(car))

    log = capsys.readouterr().out
    assert "/vehicles/{vehicle_id}/photo" in log
    for private in (str(car["id"]), "0000BBB", "Lola", file.stem, "no es una foto"):
        assert private not in log
    for private in (str(car["id"]), "0000BBB", "Lola"):
        assert private not in str(file.relative_to(settings.storage_root))
    assert saved()["audit_log"] == audited
