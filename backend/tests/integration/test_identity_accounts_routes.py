"""Gestionar las cuentas de un taller, por HTTP."""

from __future__ import annotations

import re
from collections.abc import Callable

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from httpx import Response
from identity_support import PASSWORD, WRONG_PASSWORD, FakeClock, at_once

from app.contexts.identity.domain.account import Account
from app.contexts.identity.domain.workshop import Workshop
from app.contexts.identity.ports.repositories import IdentityTransaction
from app.platform.audit import SqlAuditLog
from app.shared.principal import Role

NewBrowser = Callable[[], TestClient]
SignIn = Callable[..., TestClient]
AddAccount = Callable[..., Account]
Saved = Callable[[], dict[str, list[sa.Row]]]

ACCOUNTS = "/api/v1/accounts"
CURRENT = "/api/v1/sessions/current"
# Cuatro grupos de cuatro, sin 0, o, 1, i ni l.
TEMPORARY_PASSWORD = re.compile(r"([a-hj-km-np-z2-9]{4}-){3}[a-hj-km-np-z2-9]{4}")

OPERATIONS = {
    "deactivate": ("PATCH", "", {"is_active": False}),
    "reactivate": ("PATCH", "", {"is_active": True}),
    "reset": ("POST", "/password-resets", None),
}


def _operate(browser: TestClient, operation: str, account_id: str) -> Response:
    method, path, body = OPERATIONS[operation]
    return browser.request(method, f"{ACCOUNTS}/{account_id}{path}", json=body)


def _log_in(browser: TestClient, username: str, password: str = PASSWORD) -> Response:
    credentials = {"username": username, "password": password}
    return browser.post("/api/v1/sessions", json=credentials)


def _error(response: Response) -> tuple[int, str, dict[str, object]]:
    error = response.json()["error"]
    return response.status_code, error["code"], error["details"]


def _names(browser: TestClient, **query: str) -> list[str]:
    listed = browser.get(ACCOUNTS, params=query).json()
    return [account["username"] for account in listed["items"]]


@pytest.fixture
def lola(add_account: AddAccount, paco: Account) -> Account:
    """Cuenta `user` del taller de `paco`."""
    return add_account(paco.workshop_id, "lola")


@pytest.fixture
def east(identity: IdentityTransaction, clock: FakeClock) -> Workshop:
    """Un taller sin relacion con `paco` ni con `ana`."""
    workshop = Workshop.create("Taller Este", clock())
    with identity() as store:
        store.workshops.add(workshop)
    return workshop


# --- Consultar y crear


@pytest.mark.usefixtures("paco")
def test_owner_creates_accounts_in_the_own_workshop(
    signed_in: SignIn, new_browser: NewBrowser, ana: Account
) -> None:
    """AC-006."""
    owner = signed_in("paco")

    created = owner.post(ACCOUNTS, json={"username": "Lola "})
    colleague = owner.post(ACCOUNTS, json={"username": "marta", "role": "owner"})

    assert (created.status_code, colleague.status_code) == (201, 201)
    answer = created.json()
    assert TEMPORARY_PASSWORD.fullmatch(answer["temporary_password"])
    assert answer == {
        "account": {
            "id": answer["account"]["id"],
            "username": "lola",
            "role": "user",
            "is_active": True,
            "must_change_password": True,
            "created_at": "2026-12-22T10:00:00Z",
        },
        "temporary_password": answer["temporary_password"],
        "temporary_password_expires_at": "2026-12-29T10:00:00Z",
    }
    assert _log_in(new_browser(), "lola", answer["temporary_password"]).status_code == 201
    listed = owner.get(ACCOUNTS).json()["items"]
    roles = [(account["username"], account["role"]) for account in listed]
    assert roles == [("lola", "user"), ("marta", "owner"), ("paco", "owner")]
    assert listed[0] == answer["account"]
    assert _names(signed_in("ana")) == ["ana"]
    assert _names(owner, workshop_id=ana.workshop_id) == ["lola", "marta", "paco"]


@pytest.mark.usefixtures("paco", "ana")
def test_admin_creates_accounts_only_in_the_own_workshop(signed_in: SignIn) -> None:
    """AC-209."""
    admin = signed_in("ana")

    created = admin.post(ACCOUNTS, json={"username": "lola", "role": "owner"})

    assert created.status_code == 201
    assert _names(admin) == ["ana", "lola"]
    assert _names(signed_in("paco")) == ["paco"]


@pytest.mark.usefixtures("paco")
@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"username": "a"}, "body.username"),
        ({"username": "lola", "role": "admin"}, "body.role"),
        ({"username": "lola", "workshop_id": "otro"}, "body.workshop_id"),
        ({"role": "user"}, "body.username"),
    ],
    ids=["bad_name", "admin", "chosen_workshop", "nameless"],
)
def test_invalid_account_is_not_created(
    signed_in: SignIn, saved: Saved, body: dict[str, str], field: str
) -> None:
    """AC-205 y AC-208."""
    owner = signed_in("paco")
    before = saved()

    rejected = owner.post(ACCOUNTS, json=body)

    assert _error(rejected) == (422, "validation_error", {"fields": [field]})
    assert saved() == before


@pytest.mark.usefixtures("paco", "ana")
def test_taken_username_does_not_say_where_it_is(signed_in: SignIn, saved: Saved) -> None:
    """AC-102 y AC-206: el mismo aviso si esta en el propio taller o en otro."""
    owner = signed_in("paco")
    before = saved()

    own, other = (owner.post(ACCOUNTS, json={"username": name}) for name in ("PACO", "ana"))

    assert _error(own) == (409, "conflict", {"fields": ["body.username"]})
    assert own.json()["error"]["message"] == "Ese nombre de usuario no está disponible"
    assert (other.status_code, other.json()) == (409, own.json())
    assert saved() == before


@pytest.mark.usefixtures("paco")
def test_simultaneous_accounts_with_the_same_name_leave_only_one(signed_in: SignIn) -> None:
    """AC-108."""
    browsers = [signed_in("paco") for _ in range(2)]

    def create() -> int:
        return browsers.pop().post(ACCOUNTS, json={"username": "lola"}).status_code

    assert sorted(at_once(2, create)) == [201, 409]
    assert _names(signed_in("paco")) == ["lola", "paco"]


def test_accounts_are_given_in_pages(
    signed_in: SignIn, add_account: AddAccount, paco: Account
) -> None:
    """AC-109."""
    names = ["paco", *(f"persona-{number:02}" for number in range(59))]
    for name in reversed(names[1:]):
        add_account(paco.workshop_id, name)
    owner = signed_in("paco")

    first = owner.get(ACCOUNTS).json()
    last = owner.get(ACCOUNTS, params={"limit": 7, "offset": 55}).json()

    pages = [[account["username"] for account in page.pop("items")] for page in (first, last)]
    assert pages == [names[:50], names[55:]]
    assert first == {"total": 60, "limit": 50, "offset": 0}
    assert last == {"total": 60, "limit": 7, "offset": 55}


@pytest.mark.usefixtures("paco")
@pytest.mark.parametrize(
    ("query", "field"),
    [
        ("limit=0", "query.limit"),
        ("limit=101", "query.limit"),
        ("offset=-1", "query.offset"),
        ("offset=1000001", "query.offset"),
        ("offset=99999999999999999999", "query.offset"),
    ],
)
def test_page_out_of_range_is_rejected(signed_in: SignIn, query: str, field: str) -> None:
    """AC-109."""
    rejected = signed_in("paco").get(f"{ACCOUNTS}?{query}")

    assert _error(rejected) == (422, "validation_error", {"fields": [field]})


@pytest.mark.usefixtures("paco")
def test_consulting_accounts_does_not_wait_for_writers(
    signed_in: SignIn, identity: IdentityTransaction
) -> None:
    """Aunque el worker este guardando algo."""
    owner = signed_in("paco")

    with identity():
        assert _names(owner) == ["paco"]


# --- Desactivar, reactivar y restablecer


def test_deactivated_account_is_out_until_it_is_reactivated(
    signed_in: SignIn, new_browser: NewBrowser, lola: Account
) -> None:
    """AC-106. Al reactivarla, las sesiones de antes siguen cerradas."""
    phone, owner = signed_in("lola"), signed_in("paco")
    old_session = {"Cookie": f"session={phone.cookies['session']}"}

    deactivated = _operate(owner, "deactivate", lola.id)

    assert (deactivated.status_code, deactivated.json()["is_active"]) == (200, False)
    assert phone.get(CURRENT).status_code == 401
    assert _log_in(new_browser(), "lola").status_code == 401

    reactivated = _operate(owner, "reactivate", lola.id)

    assert reactivated.status_code == 200
    assert reactivated.json() == deactivated.json() | {"is_active": True}
    assert new_browser().get(CURRENT, headers=old_session).status_code == 401
    assert _log_in(new_browser(), "lola").status_code == 201


@pytest.mark.usefixtures("ana")
@pytest.mark.parametrize(
    ("actor", "role"), [("paco", Role.USER), ("paco", Role.OWNER), ("ana", Role.OWNER)]
)
def test_reset_password_is_the_only_one_that_works(
    signed_in: SignIn,
    new_browser: NewBrowser,
    add_account: AddAccount,
    paco: Account,
    actor: str,
    role: Role,
) -> None:
    """AC-008. Y se entra sin esperar, aunque antes hubiera muchos fallos."""
    marta = add_account(paco.workshop_id, "marta", role)
    phone, manager = signed_in("marta"), signed_in(actor)
    for _ in range(5):
        _log_in(new_browser(), "marta", WRONG_PASSWORD)
    assert _log_in(new_browser(), "marta").status_code == 429

    reset = _operate(manager, "reset", marta.id)

    password = reset.json()["temporary_password"]
    expires_at = "2026-12-29T10:00:00Z"
    answer = {"temporary_password": password, "temporary_password_expires_at": expires_at}
    assert (reset.status_code, reset.json()) == (201, answer)
    assert phone.get(CURRENT).status_code == 401
    entering = _log_in(new_browser(), "marta", password)
    assert (entering.status_code, entering.json()["must_change_password"]) == (201, True)
    assert _log_in(new_browser(), "marta").status_code == 401


def test_resetting_the_password_does_not_reactivate_the_account(
    signed_in: SignIn, new_browser: NewBrowser, lola: Account
) -> None:
    owner = signed_in("paco")
    _operate(owner, "deactivate", lola.id)

    password = _operate(owner, "reset", lola.id).json()["temporary_password"]

    assert _log_in(new_browser(), "lola", password).status_code == 401
    _operate(owner, "reactivate", lola.id)
    assert _log_in(new_browser(), "lola", password).status_code == 201


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({}, "body.is_active"),
        ({"is_active": None}, "body.is_active"),
        ({"is_active": False, "role": "owner"}, "body.role"),
    ],
    ids=["empty", "null", "role"],
)
def test_invalid_change_leaves_the_account_as_it_was(
    signed_in: SignIn, saved: Saved, lola: Account, body: dict[str, object], field: str
) -> None:
    owner = signed_in("paco")
    before = saved()

    rejected = owner.patch(f"{ACCOUNTS}/{lola.id}", json=body)

    assert _error(rejected) == (422, "validation_error", {"fields": [field]})
    assert saved() == before


def test_account_stays_active_if_its_deactivation_cannot_be_recorded(
    signed_in: SignIn, saved: Saved, lola: Account, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-211."""

    def fail(*_: object) -> None:
        raise RuntimeError("fallo simulado")

    phone, owner = signed_in("lola"), signed_in("paco")
    before = saved()
    monkeypatch.setattr(SqlAuditLog, "record", fail)

    assert _operate(owner, "deactivate", lola.id).status_code == 500
    assert saved() == before
    assert phone.get(CURRENT).status_code == 200


# --- Quien puede


@pytest.mark.usefixtures("lola")
@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", ""), ("POST", ""), ("PATCH", "/1"), ("POST", "/1/password-resets")],
)
def test_user_cannot_manage_accounts(signed_in: SignIn, method: str, path: str) -> None:
    """AC-203. El rol se mira antes que los datos, que aqui faltan."""
    refused = signed_in("lola").request(method, f"{ACCOUNTS}{path}")

    assert _error(refused) == (403, "permission_denied", {})


@pytest.mark.parametrize("operation", OPERATIONS)
@pytest.mark.parametrize(("actor", "target"), [("rosa", "ana"), ("rosa", "rosa"), ("ana", "ana")])
def test_admin_accounts_and_the_own_one_are_protected(
    signed_in: SignIn,
    add_account: AddAccount,
    saved: Saved,
    ana: Account,
    actor: str,
    target: str,
    operation: str,
) -> None:
    """AC-208. `rosa` es responsable en el mismo taller que el `admin`."""
    accounts = {"ana": ana, "rosa": add_account(ana.workshop_id, "rosa", Role.OWNER)}
    manager = signed_in(actor)
    before = saved()

    refused = _operate(manager, operation, accounts[target].id)

    assert _error(refused) == (403, "permission_denied", {})
    assert saved() == before


@pytest.mark.usefixtures("paco", "ana")
@pytest.mark.parametrize(
    ("actor", "role", "operation"),
    [
        (actor, role, operation)
        for actor in ("paco", "ana")
        for role in Role
        for operation in OPERATIONS
        # Lo unico que el `admin` puede hacer en otro taller (ADR-0016).
        if (actor, role, operation) != ("ana", Role.OWNER, "reset")
    ],
)
def test_account_of_another_workshop_is_not_found(
    signed_in: SignIn,
    add_account: AddAccount,
    saved: Saved,
    east: Workshop,
    actor: str,
    role: Role,
    operation: str,
) -> None:
    """AC-204 y AC-209 (TEST-R010): igual que si no existiera, y nada cambia."""
    luis = add_account(east.id, "luis", role)
    signed_in("luis")
    manager = signed_in(actor)
    before = saved()

    refused = _operate(manager, operation, luis.id)

    assert _error(refused) == (404, "not_found", {})
    assert refused.json()["error"]["message"] == "No se encontró la cuenta"
    assert refused.json() == _operate(manager, operation, "no-existe").json()
    assert "luis" not in _names(manager)
    assert saved() == before
