"""`GET /api/v1/admin-actions` (system_contracts.md).

AC-005, AC-106 a AC-108, AC-111 y AC-301 a AC-303. Las acciones se hacen con los casos de uso de
verdad, que son los que anotan en `audit_log`.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest
import sqlalchemy as sa
from documents_support import Json, assert_refused
from fastapi.testclient import TestClient
from identity_support import NEW_PASSWORD, PASSWORD, FakeClock
from vehicles_support import a_model, add

from app.config import Settings
from app.container import Container
from app.contexts.identity.domain.account import Account
from app.contexts.vehicles.domain.vehicle_model import Fuel, VehicleKind
from app.shared.audit import AuditEntry
from app.shared.principal import Principal, Role

pytestmark = pytest.mark.usefixtures("no_initial_models")

ACTIONS = "/api/v1/admin-actions"
SignIn = Callable[..., TestClient]
Line = tuple[str, str | None, str | None, bool]


@pytest.fixture
def settings(settings: Settings) -> Settings:
    """La hora de una copia sale en la del servidor."""
    return settings.model_copy(update={"tz": "Europe/Madrid"})


@pytest.fixture
def admin(signed_in: SignIn, ana: Account) -> TestClient:
    return signed_in(ana.username)


@pytest.fixture
def as_ana(ana: Account) -> Principal:
    return Principal(ana.id, ana.workshop_id, Role.ADMIN)


@pytest.fixture
def lola(signed_in: SignIn, add_account: Callable[..., Account], paco: Account) -> TestClient:
    """Una cuenta `user` del taller de Paco."""
    add_account(paco.workshop_id, "lola")
    return signed_in("lola")


# Creada con `create-admin`: es lo primero que hay en el registro.
ANAS_WORKSHOP: Line = ("workshop.created", None, "Taller Norte", False)


def lines(body: Json) -> list[Line]:
    return [
        (each["action"], each["actor"], each["target"], each["target_gone"])
        for each in body["items"]
    ]


def test_what_the_administration_did_most_recent_first(
    admin: TestClient,
    app_container: Container,
    as_ana: Principal,
    ana: Account,
    clock: FakeClock,
) -> None:
    """AC-005."""
    clock.advance(seconds=1)
    _, eva = app_container.workshops.create(as_ana, "Taller Este", "eva")
    clock.advance(seconds=1)
    app_container.branding.rename(as_ana, "Taller de Ana")
    clock.advance(seconds=1)
    app_container.accounts.reset_password(as_ana, eva.account.id)
    clock.advance(seconds=1)
    connected = AuditEntry(
        "backup.destination_connected", "s3:s3.example.com", ana.id, None, clock()
    )
    app_container.install_log.record(connected)
    clock.advance(seconds=1)
    restored = AuditEntry("backup.restored", "20261222T020000Z-diaria", ana.id, None, clock())
    app_container.install_log.record(restored)

    response = admin.get(ACTIONS)

    assert response.status_code == 200
    body = response.json()
    assert lines(body) == [
        ("backup.restored", "ana", "2026-12-22 03:00", False),
        ("backup.destination_connected", "ana", "s3: s3.example.com", False),
        ("account.password_reset", "ana", "eva", False),
        ("installation.renamed", "ana", None, False),
        ("workshop.created", "ana", "Taller Este", False),
        ANAS_WORKSHOP,
    ]
    assert (body["total"], body["limit"], body["offset"]) == (6, 20, 0)
    newest = body["items"][0]
    assert set(newest) == {"id", "occurred_at", "action", "actor", "target", "target_gone"}
    assert newest["occurred_at"] == "2026-12-22T10:00:05Z"


def test_what_happens_inside_a_workshop_is_not_shown(
    admin: TestClient,
    app_container: Container,
    as_ana: Principal,
    ana: Account,
    paco: Account,
    clock: FakeClock,
) -> None:
    """AC-106: lo de los responsables, y lo que el `admin` hace como responsable de su taller."""
    as_paco = Principal(paco.id, paco.workshop_id, Role.OWNER)
    marta = app_container.accounts.create(as_paco, "marta", Role.USER).account
    app_container.accounts.reset_password(as_paco, marta.id)
    luis = app_container.accounts.create(as_ana, "luis", Role.USER).account
    app_container.accounts.reset_password(as_ana, luis.id)
    # Crear un modelo lo hace cualquier cuenta (VEH-R005): no es administracion.
    app_container.vehicle_models.create(
        as_paco,
        kind=VehicleKind.CAR,
        brand="SEAT",
        name="Toledo",
        year_from=1999,
        fuel=Fuel.DIESEL,
        engine_code="ALH",
    )
    for action in ("document.deleted", "customer.deleted", "vehicle_unit.deleted"):
        entry = AuditEntry(action, "algo-del-taller", paco.id, paco.workshop_id, clock())
        app_container.install_log.record(entry)

    body = admin.get(ACTIONS).json()

    assert lines(body) == [ANAS_WORKSHOP]
    assert body["total"] == 1


def test_by_their_name_now_or_that_they_are_gone(
    admin: TestClient, app_container: Container, as_ana: Principal, clock: FakeClock
) -> None:
    """AC-107."""
    clock.advance(seconds=1)
    south, _ = app_container.workshops.create(as_ana, "Taller Sur", "pepe")
    clock.advance(seconds=1)
    app_container.workshops.change(as_ana, south.id, "Taller del Sur", None)
    clock.advance(seconds=1)
    upholstery = app_container.categories.create(as_ana, "Tapicería", None)
    clock.advance(seconds=1)
    app_container.categories.delete(as_ana, upholstery.id)
    clock.advance(seconds=1)
    model = a_model()
    add(app_container.vehicles_transaction, model)
    app_container.vehicle_models.change(as_ana, model.id, {"name": "Ibiza ST"})

    assert lines(admin.get(ACTIONS).json()) == [
        ("vehicle_model.updated", "ana", "SEAT Ibiza ST, 1999 a 2002", False),
        ("category.deleted", "ana", None, True),
        ("category.created", "ana", None, True),
        ("workshop.renamed", "ana", "Taller del Sur", False),
        ("workshop.created", "ana", "Taller del Sur", False),
        ANAS_WORKSHOP,
    ]


def test_what_was_done_from_the_server(
    admin: TestClient, app_container: Container, paco: Account, clock: FakeClock
) -> None:
    """AC-108: `create-admin`, `reset-admin-password` y `grant-admin`."""
    clock.advance(seconds=1)
    app_container.admin_accounts.create("Taller Oeste", "olga", PASSWORD)
    clock.advance(seconds=1)
    app_container.admin_accounts.reset_password("olga", NEW_PASSWORD)
    clock.advance(seconds=1)
    app_container.admin_accounts.make_admin("paco")

    assert lines(admin.get(ACTIONS).json())[:3] == [
        ("account.made_admin", None, "paco", False),
        ("account.password_reset", None, "olga", False),
        ("workshop.created", None, "Taller Oeste", False),
    ]


def test_20_at_a_time(
    admin: TestClient, app_container: Container, ana: Account, clock: FakeClock
) -> None:
    """AC-111: con la de `create-admin`, 45."""
    for _ in range(44):
        clock.advance(seconds=1)
        app_container.install_log.record(
            AuditEntry("jobs.retried", "failed", ana.id, None, clock())
        )

    pages = [admin.get(ACTIONS, params={"offset": offset}).json() for offset in (0, 20, 40)]

    assert [len(page["items"]) for page in pages] == [20, 20, 5]
    assert {page["total"] for page in pages} == {45}
    assert lines(pages[2])[-1] == ANAS_WORKSHOP
    moments = [each["occurred_at"] for page in pages for each in page["items"]]
    assert moments == sorted(moments, reverse=True)


@pytest.mark.parametrize(
    "params",
    [{"limit": 51}, {"limit": 0}, {"offset": -1}],
    ids=["limit_51", "limit_0", "offset_negative"],
)
def test_a_page_out_of_range_is_refused(admin: TestClient, params: dict[str, int]) -> None:
    response = admin.get(ACTIONS, params=params)

    assert (response.status_code, response.json()["error"]["code"]) == (422, "validation_error")


def test_looking_records_nothing(
    admin: TestClient, saved: Callable[[], dict[str, list[sa.Row]]]
) -> None:
    before = saved()

    assert admin.get(ACTIONS).status_code == 200

    assert saved() == before


@pytest.mark.parametrize("who", ["owner", "lola"])
def test_only_the_admin_reads_it(who: str, request: pytest.FixtureRequest) -> None:
    """AC-301."""
    browser: TestClient = request.getfixturevalue(who)

    assert_refused(browser.get(ACTIONS), 403)


def test_without_a_session(new_browser: Callable[[], TestClient]) -> None:
    response = new_browser().get(ACTIONS)

    assert (response.status_code, response.json()["error"]["code"]) == (401, "unauthenticated")


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_it_cannot_be_changed(admin: TestClient, method: str) -> None:
    """AC-303: no hay ninguna ruta para cambiar o borrar una accion."""
    first = admin.get(ACTIONS).json()["items"][0]["id"]

    assert admin.request(method.upper(), ACTIONS).status_code == 405
    assert admin.request(method.upper(), f"{ACTIONS}/{first}").status_code == 404
    assert admin.get(ACTIONS).json()["total"] == 1
