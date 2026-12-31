"""`GET /api/v1/system-status` (system_contracts.md).

AC-001, AC-101 a AC-104, AC-201, AC-301 y AC-302. Los discos son falsos: ninguna prueba llena uno.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

import pytest
import sqlalchemy as sa
from documents_support import Json, assert_refused
from fastapi import FastAPI
from fastapi.testclient import TestClient
from identity_support import FakeClock
from system_support import GB, FakeDisks

from app.container import Container
from app.contexts.identity.domain.account import Account
from app.contexts.ops.domain.system import Service
from app.main import create_app
from app.platform.migrations import head_revision
from app.version import VERSION

pytestmark = pytest.mark.usefixtures("no_initial_models")

STATUS = "/api/v1/system-status"
SignIn = Callable[..., TestClient]


@pytest.fixture
def disks() -> FakeDisks:
    return FakeDisks()


@pytest.fixture
def app(app_container: Container, disks: FakeDisks) -> FastAPI:
    """Con los discos falsos, puestos antes de crear la aplicacion."""
    app_container.disks = disks
    return create_app(container=app_container)


@pytest.fixture
def places(app_container: Container) -> dict[str, Path]:
    settings = app_container.settings
    return {
        "database": settings.database_path.parent,
        "documents": settings.storage_root,
        "backups": settings.backup_target_path,
    }


@pytest.fixture
def admin(signed_in: SignIn, ana: Account) -> TestClient:
    return signed_in(ana.username)


@pytest.fixture
def lola(signed_in: SignIn, add_account: Callable[..., Account], paco: Account) -> TestClient:
    """Una cuenta `user` del taller de Paco."""
    add_account(paco.workshop_id, "lola")
    return signed_in("lola")


def beat(container: Container, service: Service, clock: FakeClock) -> None:
    container.heartbeats[service].beat(service, clock.now)


def services(body: Json) -> dict[str, tuple[str, str | None]]:
    return {each["name"]: (each["state"], each["last_seen_at"]) for each in body["services"]}


def test_all_well(
    admin: TestClient,
    app_container: Container,
    disks: FakeDisks,
    places: dict[str, Path],
    clock: FakeClock,
) -> None:
    """AC-001, y AC-302: esto y nada mas, nada de ningun taller."""
    for place in places.values():
        disks.put(place)
    beat(app_container, Service.WORKER, clock)
    clock.advance(seconds=20)
    beat(app_container, Service.COPIAS, clock)

    response = admin.get(STATUS)

    assert response.status_code == 200
    assert response.json() == {
        "version": VERSION,
        "database": {"revision": head_revision(), "up_to_date": True},
        "disks": [
            {
                "holds": ["database", "documents", "backups"],
                "state": "ok",
                "free_bytes": 40 * GB,
                "total_bytes": 80 * GB,
            }
        ],
        "services": [
            {"name": "worker", "state": "running", "last_seen_at": "2026-12-22T10:00:00Z"},
            {"name": "copias", "state": "running", "last_seen_at": "2026-12-22T10:00:20Z"},
        ],
    }


def test_looking_records_nothing(
    admin: TestClient, saved: Callable[[], dict[str, list[sa.Row]]]
) -> None:
    """system_contracts.md: solo mira, tampoco en `audit_log`."""
    before = saved()

    assert admin.get(STATUS).status_code == 200

    assert saved() == before


@pytest.mark.parametrize(
    ("ago", "state"),
    [(timedelta(minutes=3), "running"), (timedelta(minutes=4), "stopped")],
    ids=["3_min", "4_min"],
)
def test_a_service_without_a_beat_in_3_minutes_is_stopped(
    admin: TestClient, app_container: Container, clock: FakeClock, ago: timedelta, state: str
) -> None:
    """AC-101: parado desde su ultimo latido."""
    beat(app_container, Service.WORKER, clock)
    clock.advance(seconds=ago.total_seconds())

    found = services(admin.get(STATUS).json())

    assert found["worker"] == (state, "2026-12-22T10:00:00Z")


def test_services_that_never_beat(admin: TestClient, app_container: Container) -> None:
    """AC-102: una instalacion nueva."""
    app_container.settings.backup_target_path.mkdir(parents=True)

    found = services(admin.get(STATUS).json())

    assert found == {"worker": ("never_seen", None), "copias": ("never_seen", None)}


def test_each_disk_with_what_it_holds_and_how_it_is(
    admin: TestClient, disks: FakeDisks, places: dict[str, Path]
) -> None:
    """AC-103 y AC-104: la base de datos y las copias en un disco; los documentos, casi sin sitio,
    en otro."""
    disks.put(places["database"], device=1, free=4 * GB)
    disks.put(places["documents"], device=2, free=GB + GB // 2)
    disks.put(places["backups"], device=1, free=4 * GB)

    found = admin.get(STATUS).json()["disks"]

    assert found == [
        {
            "holds": ["database", "backups"],
            "state": "low",
            "free_bytes": 4 * GB,
            "total_bytes": 80 * GB,
        },
        {
            "holds": ["documents"],
            "state": "full",
            "free_bytes": GB + GB // 2,
            "total_bytes": 80 * GB,
        },
    ]


def test_without_the_backups_disk(
    admin: TestClient,
    app_container: Container,
    disks: FakeDisks,
    places: dict[str, Path],
    clock: FakeClock,
) -> None:
    """AC-201: el disco no se encuentra, de `copias` no se sabe, y mirar no crea la carpeta."""
    disks.put(places["database"])
    disks.put(places["documents"])
    beat(app_container, Service.WORKER, clock)

    body = admin.get(STATUS).json()

    assert body["disks"][1] == {
        "holds": ["backups"],
        "state": "missing",
        "free_bytes": None,
        "total_bytes": None,
    }
    assert services(body)["copias"] == ("unknown", None)
    assert not places["backups"].exists()


@pytest.mark.parametrize("who", ["owner", "lola"])
def test_only_the_admin_looks(who: str, request: pytest.FixtureRequest) -> None:
    """AC-301."""
    browser: TestClient = request.getfixturevalue(who)

    assert_refused(browser.get(STATUS), 403)


def test_without_a_session(new_browser: Callable[[], TestClient]) -> None:
    response = new_browser().get(STATUS)

    assert (response.status_code, response.json()["error"]["code"]) == (401, "unauthenticated")
