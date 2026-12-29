"""Las copias por HTTP: el estado, la lista, hacer una copia y como va un encargo.

AC-003, AC-202, AC-301 y ops_contracts.md, «Endpoints HTTP». El servidor esta en la hora de Madrid.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from documents_support import Json, assert_refused
from fastapi.testclient import TestClient
from identity_support import PASSWORD, FakeClock, SpyHasher
from pydantic import SecretStr

from app.config import Settings
from app.container import Container
from app.contexts.identity.domain.account import Account
from app.contexts.ops.domain.backup import Backup, BackupOrigin, FailureReason
from app.contexts.ops.domain.destination import Destination, DestinationKind, RemotePlace
from app.contexts.ops.domain.request import BackupRequest, RequestKind
from app.main import create_app

pytestmark = pytest.mark.usefixtures("no_initial_models")

STATUS = "/api/v1/backup-status"
BACKUPS = "/api/v1/backups"
REQUESTS = "/api/v1/backup-requests"

SignIn = Callable[..., TestClient]


@pytest.fixture
def settings(settings: Settings) -> Settings:
    """Lo que se ve, en la hora del servidor; lo que se guarda, en UTC."""
    return settings.model_copy(update={"tz": "Europe/Madrid"})


@pytest.fixture
def admin(signed_in: SignIn, ana: Account) -> TestClient:
    return signed_in(ana.username)


@pytest.fixture
def lola(signed_in: SignIn, add_account: Callable[..., Account], paco: Account) -> TestClient:
    """Una cuenta `user` del taller de Paco."""
    add_account(paco.workshop_id, "lola")
    return signed_in("lola")


def take(container: Container, clock: FakeClock, origin: BackupOrigin) -> Backup:
    """Una copia de verdad, y la siguiente una hora despues."""
    backup = container.take_backup.run(origin, clock())
    clock.advance(hours=1)
    return backup


def listed(container: Container, backup: Backup, label: str) -> Json:
    return {
        "id": backup.id,
        "label": label,
        "origin": backup.origin.value,
        "bytes": container.backup_store.manifest(backup.id).bytes,
        "in_drive": False,
        "expires_at": None,
    }


@pytest.mark.parametrize(
    ("method", "path"),
    [("get", STATUS), ("get", BACKUPS), ("post", BACKUPS), ("get", f"{REQUESTS}/uno")],
)
@pytest.mark.parametrize("who", ["owner", "lola"])
def test_only_the_admin(request: pytest.FixtureRequest, who: str, method: str, path: str) -> None:
    """AC-301 y WKS-R005: ni el responsable de un taller ni una cuenta normal."""
    browser: TestClient = request.getfixturevalue(who)
    assert_refused(browser.request(method, path), 403)


def test_the_admin_asks_for_a_backup_and_sees_it_done(
    admin: TestClient, app_container: Container
) -> None:
    """AC-003: el encargo queda pendiente, y al hacerlo `copias`, la copia encabeza la lista."""
    asked = admin.post(BACKUPS)

    assert asked.status_code == 202
    request = asked.json()
    assert request == {
        "id": request["id"],
        "kind": "backup",
        "status": "pending",
        "reason": None,
        "backup_id": None,
        "requested_at": "2026-12-22T10:00:00Z",
        "finished_at": None,
    }
    assert admin.get(f"{REQUESTS}/{request['id']}").json() == request
    assert admin.get(STATUS).json()["requests"] == [request]

    app_container.serve_requests.run_next()

    done = admin.get(f"{REQUESTS}/{request['id']}").json()
    assert (done["status"], done["finished_at"]) == ("done", "2026-12-22T10:00:00Z")
    [backup] = admin.get(BACKUPS).json()["items"]
    assert (backup["id"], backup["origin"], backup["label"]) == (
        done["backup_id"],
        "manual",
        "2026-12-22 11:00",
    )
    assert admin.get(STATUS).json()["requests"] == []


def test_a_request_that_is_not_there(admin: TestClient) -> None:
    assert_refused(admin.get(f"{REQUESTS}/no-existe"), 404)


def test_backups_most_recent_first(
    admin: TestClient, app_container: Container, clock: FakeClock
) -> None:
    daily = take(app_container, clock, BackupOrigin.DAILY)
    manual = take(app_container, clock, BackupOrigin.MANUAL)
    imported = take(app_container, clock, BackupOrigin.IMPORTED)

    response = admin.get(BACKUPS)

    assert response.status_code == 200
    assert response.json() == {
        "items": [
            listed(app_container, imported, "2026-12-22 13:00")
            | {"expires_at": "2026-12-24T12:00:00Z"},
            listed(app_container, manual, "2026-12-22 12:00"),
            listed(app_container, daily, "2026-12-22 11:00"),
        ],
        "total": 3,
        "limit": 20,
        "offset": 0,
    }


def test_backups_come_in_pages(
    admin: TestClient, app_container: Container, clock: FakeClock
) -> None:
    """API-R004: de 1 a 50, 20 si no se dice."""
    backups = [take(app_container, clock, BackupOrigin.DAILY) for _ in range(3)]

    page = admin.get(BACKUPS, params={"limit": 1, "offset": 1}).json()

    assert [item["id"] for item in page["items"]] == [backups[1].id]
    assert (page["total"], page["limit"], page["offset"]) == (3, 1, 1)
    for wrong in ({"limit": 0}, {"limit": 51}, {"offset": -1}):
        assert admin.get(BACKUPS, params=wrong).status_code == 422


def test_a_backup_whose_listing_cannot_be_read_is_still_listed(
    admin: TestClient, app_container: Container, clock: FakeClock
) -> None:
    backup = take(app_container, clock, BackupOrigin.DAILY)
    listing = app_container.settings.backup_target_path / "copias" / backup.id / "lista.json"
    listing.write_text("no es una lista")

    [item] = admin.get(BACKUPS).json()["items"]

    assert (item["id"], item["bytes"]) == (backup.id, None)


def test_the_status_of_a_new_install(admin: TestClient) -> None:
    """Sin ninguna copia, la diaria toca ya. Drive no esta conectado hasta su pieza."""
    status = admin.get(STATUS).json()

    assert status.pop("free_bytes") > 0
    assert status == {
        "has_key": False,
        "key_changed": False,
        "next_daily_at": "2026-12-22T10:00:00Z",
        "last_backup": None,
        "destination": {
            "connected": False,
            "kind": None,
            "host": None,
            "path": None,
            "folder": "open-garage-exportaciones",
            "last_upload_at": None,
            "last_failure_at": None,
            "last_failure_reason": None,
            "remote_backups": [],
        },
        "requests": [],
        "last_failure": None,
    }


def test_the_status_after_a_daily_and_a_manual(
    admin: TestClient, app_container: Container, clock: FakeClock
) -> None:
    """La proxima diaria es manana a las 3:00 de Madrid. La ultima copia, la que sea."""
    take(app_container, clock, BackupOrigin.DAILY)
    manual = take(app_container, clock, BackupOrigin.MANUAL)

    status = admin.get(STATUS).json()

    assert status["next_daily_at"] == "2026-12-23T02:00:00Z"
    assert status["last_backup"] == {
        "id": manual.id,
        "label": "2026-12-22 12:00",
        "bytes": app_container.backup_store.manifest(manual.id).bytes,
    }


def test_the_next_daily_counts_only_dailies(
    admin: TestClient, app_container: Container, clock: FakeClock
) -> None:
    """Una hecha a mano no sustituye a la diaria: si hoy no hay diaria, toca ya."""
    take(app_container, clock, BackupOrigin.MANUAL)
    assert admin.get(STATUS).json()["next_daily_at"] == "2026-12-22T11:00:00Z"


def test_the_status_shows_the_last_failure_of_the_week(
    admin: TestClient, app_container: Container, clock: FakeClock
) -> None:
    """El panel ve por que fallo, con el motivo de la lista (OPS-R012)."""
    request = BackupRequest.new(RequestKind.BACKUP, clock(), requested_by="cuenta-admin")
    app_container.ops_state.enqueue(request)
    failed = request.started(clock()).failed(clock(), FailureReason.STORAGE_FULL)
    app_container.ops_state.save(failed)

    assert admin.get(STATUS).json()["last_failure"] == {
        "kind": "backup",
        "reason": "storage_full",
        "at": "2026-12-22T10:00:00Z",
    }
    clock.advance(days=7, seconds=1)
    assert admin.get(STATUS).json()["last_failure"] is None


@pytest.fixture
def with_key(
    app_container: Container, clock: FakeClock, hasher: SpyHasher, ana: Account
) -> Iterator[Callable[[str], TestClient]]:
    """La misma instalacion, con una clave de cifrado en `.env`."""
    containers: list[Container] = []

    def sign_in(key: str) -> TestClient:
        settings = app_container.settings.model_copy(
            update={"backup_encryption_key": SecretStr(key)}
        )
        containers.append(Container(settings, clock, hasher))
        browser = TestClient(create_app(container=containers[-1]), base_url="https://testserver")
        credentials = {"username": ana.username, "password": PASSWORD}
        assert browser.post("/api/v1/sessions", json=credentials).status_code == 201
        return browser

    yield sign_in
    for container in containers:
        container.engine.dispose()


@pytest.mark.parametrize(("length", "has_key"), [(31, False), (32, True), (44, True)])
def test_the_status_says_if_there_is_a_key_never_which(
    with_key: Callable[[str], TestClient], length: int, has_key: bool
) -> None:
    """OPS-R005 y SEC-R015: de 32 caracteres en adelante. Ninguna respuesta la lleva."""
    key = "clave-de-cifrado-inventada-" * 2
    browser = with_key(key[:length])

    response = browser.get(STATUS)

    assert response.json()["has_key"] is has_key
    assert key[:length] not in response.text


@pytest.mark.parametrize("method", ["get", "post"])
def test_a_backup_disk_that_is_not_there(
    admin: TestClient, app_container: Container, method: str
) -> None:
    """AC-202: la carpeta de las copias no se puede usar. El estado lo dice, con su motivo, y
    no se puede pedir una copia. La lista sale vacia: no hay copias que ver."""
    app_container.settings.backup_target_path.write_text("no es una carpeta")

    response = admin.request(method, STATUS if method == "get" else BACKUPS)

    assert response.status_code == 503
    error = response.json()["error"]
    assert (error["code"], error["details"]) == (
        "service_unavailable",
        {"reason": "target_unavailable"},
    )


def test_the_status_and_the_list_say_what_is_also_outside(
    admin: TestClient, app_container: Container, clock: FakeClock
) -> None:
    """AC-010 y AC-014: lo que hay en el destino, segun la ultima vez que se miro."""
    copy = take(app_container, clock, BackupOrigin.DAILY)
    place = RemotePlace(DestinationKind.S3, "s3.example.com", "copias-del-taller")
    app_container.ops_state.save_destination(Destination.connected_to(place, "f" * 64))
    app_container.ops_state.record_remote_backups(place, [copy.id, "20261201T020000Z-diaria"])

    status = admin.get(STATUS).json()

    assert status["destination"]["remote_backups"] == [copy.id, "20261201T020000Z-diaria"]
    assert admin.get(BACKUPS).json()["items"] == [
        listed(app_container, copy, "2026-12-22 11:00") | {"in_drive": True}
    ]


def test_without_the_backup_disk_the_list_is_empty(
    admin: TestClient, app_container: Container
) -> None:
    """AC-202: no hay copias que ver, y la lista no necesita estado.db."""
    app_container.settings.backup_target_path.write_text("no es una carpeta")

    response = admin.get(BACKUPS)

    assert response.status_code == 200
    assert response.json()["items"] == []
