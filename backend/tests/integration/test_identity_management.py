"""Gestion de talleres y cuentas: permisos, anotaciones y transacciones, sin pasar por HTTP."""

from __future__ import annotations

import socket
from collections.abc import Callable
from dataclasses import replace

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from identity_support import NEW_PASSWORD, NOW, FakeClock, SpyHasher

from app.config import Settings
from app.container import Container
from app.contexts.identity.adapters.management_routes import TemporaryPasswordResponse
from app.contexts.identity.domain.account import Account
from app.contexts.identity.ports.repositories import IdentityTransaction
from app.platform.audit import SqlAuditLog
from app.shared.errors import PermissionDeniedError, UnauthenticatedError
from app.shared.pagination import Page
from app.shared.principal import Principal, Role

AddAccount = Callable[..., Account]
Saved = Callable[[], dict[str, list[sa.Row]]]
# Quien lo pide y la cuenta afectada, o cuyo taller es el afectado.
Operation = Callable[[Container, Principal, Account], object]

READ_ACCOUNTS: dict[str, Operation] = {
    "list_accounts": lambda app, actor, _: app.accounts.list_page(actor, Page()),
}
WRITE_ACCOUNTS: dict[str, Operation] = {
    "create_account": lambda app, actor, _: app.accounts.create(actor, "luis", Role.USER),
    "deactivate": lambda app, actor, target: app.accounts.set_active(actor, target.id, False),
    "reset": lambda app, actor, target: app.accounts.reset_password(actor, target.id),
}
READ_WORKSHOPS: dict[str, Operation] = {
    "list_workshops": lambda app, actor, _: app.workshops.list_page(actor, Page()),
    "get_workshop": lambda app, actor, target: app.workshops.get(actor, target.workshop_id),
    "list_owners": lambda app, actor, target: app.workshops.list_owners(
        actor, target.workshop_id, Page()
    ),
    "change_nothing": lambda app, actor, target: app.workshops.change(
        actor, target.workshop_id, None, None
    ),
}
WRITE_WORKSHOPS: dict[str, Operation] = {
    "create_workshop": lambda app, actor, _: app.workshops.create(actor, "Taller Este", "luis"),
    "change_workshop": lambda app, actor, target: app.workshops.change(
        actor, target.workshop_id, "Otro nombre", None
    ),
}

ON_ACCOUNTS = READ_ACCOUNTS | WRITE_ACCOUNTS
ON_WORKSHOPS = READ_WORKSHOPS | WRITE_WORKSHOPS
WRITES = WRITE_ACCOUNTS | WRITE_WORKSHOPS


def _any_of(operations: dict[str, Operation]) -> pytest.MarkDecorator:
    return pytest.mark.parametrize("operation", operations.values(), ids=operations)


def _principal(account: Account) -> Principal:
    return Principal(account.id, account.workshop_id, account.role)


@pytest.fixture
def rosa(add_account: AddAccount, ana: Account) -> Account:
    """Responsable en el taller del `admin`."""
    return add_account(ana.workshop_id, "rosa", Role.OWNER)


# --- Permisos, aunque una ruta olvidara exigir el rol


@_any_of(ON_ACCOUNTS | ON_WORKSHOPS)
def test_user_cannot_manage_anything(
    app_container: Container, add_account: AddAccount, paco: Account, operation: Operation
) -> None:
    """AC-203."""
    lola = add_account(paco.workshop_id, "lola")

    with pytest.raises(PermissionDeniedError):
        operation(app_container, _principal(lola), paco)


@_any_of(ON_WORKSHOPS)
def test_owner_cannot_manage_workshops(
    app_container: Container, paco: Account, operation: Operation
) -> None:
    """AC-203: tampoco el suyo."""
    with pytest.raises(PermissionDeniedError):
        operation(app_container, _principal(paco), paco)


# --- Anotaciones


def _recorded(saved: Saved) -> list[tuple[object, ...]]:
    """Minuto, accion, afectado, autor y taller de lo anotado desde que empieza la prueba."""
    return sorted(
        (
            (row.occurred_at - NOW).total_seconds() / 60,
            row.action,
            row.target_id,
            row.actor_account_id,
            row.workshop_id,
        )
        for row in saved()["audit_log"]
        if row.occurred_at > NOW
    )


def test_every_action_on_an_account_is_recorded_with_its_author(
    app_container: Container, clock: FakeClock, saved: Saved, ana: Account, paco: Account
) -> None:
    """AC-008 y AC-112: cada minuto, una accion. Las que no cambian nada no se anotan."""
    accounts, owner = app_container.accounts, _principal(paco)

    clock.advance(minutes=1)
    lola = accounts.create(owner, "lola", Role.USER).account
    for is_active in (False, False, True, True):
        clock.advance(minutes=1)
        accounts.set_active(owner, lola.id, is_active)
    clock.advance(minutes=1)
    accounts.reset_password(_principal(ana), paco.id)

    assert _recorded(saved) == [
        (1, "account.created", lola.id, paco.id, paco.workshop_id),
        (2, "account.deactivated", lola.id, paco.id, paco.workshop_id),
        (4, "account.reactivated", lola.id, paco.id, paco.workshop_id),
        (6, "account.password_reset", paco.id, ana.id, paco.workshop_id),
    ]


def test_every_action_on_a_workshop_is_recorded_with_its_author(
    app_container: Container, clock: FakeClock, saved: Saved, ana: Account
) -> None:
    """AC-008 y AC-112: igual, y dos cambios a la vez dejan dos anotaciones."""
    workshops, admin = app_container.workshops, _principal(ana)

    clock.advance(minutes=1)
    east, password = workshops.create(admin, "Taller Este", "luis")
    for name, is_active in (
        ("Taller Oeste", None),
        ("Taller Oeste", False),
        (None, False),
        (None, True),
        ("Taller Este", False),
    ):
        clock.advance(minutes=1)
        workshops.change(admin, east.id, name, is_active)

    assert _recorded(saved) == [
        (1, "account.created", password.account.id, ana.id, east.id),
        (1, "workshop.created", east.id, ana.id, east.id),
        (2, "workshop.renamed", east.id, ana.id, east.id),
        (3, "workshop.deactivated", east.id, ana.id, east.id),
        (5, "workshop.reactivated", east.id, ana.id, east.id),
        (6, "workshop.deactivated", east.id, ana.id, east.id),
        (6, "workshop.renamed", east.id, ana.id, east.id),
    ]


@_any_of(WRITES)
def test_nothing_is_saved_if_it_cannot_be_recorded(
    app_container: Container,
    saved: Saved,
    ana: Account,
    rosa: Account,
    operation: Operation,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AC-211 e IDN-R013."""

    def fail(*_: object) -> None:
        raise RuntimeError("fallo simulado")

    before = saved()
    monkeypatch.setattr(SqlAuditLog, "record", fail)

    with pytest.raises(RuntimeError):
        operation(app_container, _principal(ana), rosa)

    assert saved() == before


# --- Lo que ocurre mientras tanto


def test_two_owners_cannot_deactivate_each_other_at_once(
    app_container: Container, add_account: AddAccount, saved: Saved, paco: Account
) -> None:
    """AC-111. La peticion de `marta` ya habia pasado el control de la sesion."""
    marta = add_account(paco.workshop_id, "marta", Role.OWNER)

    app_container.accounts.set_active(_principal(paco), marta.id, False)
    with pytest.raises(UnauthenticatedError):
        app_container.accounts.set_active(_principal(marta), paco.id, False)

    active = {row.username: row.is_active for row in saved()["account"]}
    assert active == {"paco": True, "marta": False}


@pytest.mark.parametrize("what", ["account", "workshop"])
@_any_of(WRITES)
def test_action_is_refused_if_its_author_is_deactivated_meanwhile(
    app_container: Container,
    identity: IdentityTransaction,
    saved: Saved,
    ana: Account,
    rosa: Account,
    operation: Operation,
    what: str,
) -> None:
    with identity() as store:
        if what == "account":
            store.accounts.update(replace(ana, is_active=False))
        else:
            workshop = store.workshops.get(ana.workshop_id)
            assert workshop is not None
            store.workshops.update(replace(workshop, is_active=False))
    before = saved()

    with pytest.raises(UnauthenticatedError):
        operation(app_container, _principal(ana), rosa)

    assert saved() == before


@pytest.mark.parametrize("name", ["create_account", "reset", "create_workshop"])
def test_others_can_write_while_the_password_is_processed(
    app_container: Container,
    identity: IdentityTransaction,
    hasher: SpyHasher,
    ana: Account,
    rosa: Account,
    name: str,
) -> None:
    """PERS-R002: Argon2id tarda, y nunca con una transaccion abierta."""
    writes = []

    def meanwhile() -> None:
        with identity() as store:
            store.accounts.update(rosa)
        writes.append(rosa)

    hasher.meanwhile = meanwhile

    WRITES[name](app_container, _principal(ana), rosa)

    assert len(writes) == 1


# --- Contrasenas temporales


def test_temporary_passwords_are_neither_stored_nor_logged(
    signed_in: Callable[..., TestClient],
    settings: Settings,
    rosa: Account,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-210."""
    admin = signed_in("ana")
    answers = [
        admin.post("/api/v1/accounts", json={"username": "lola"}),
        admin.post(f"/api/v1/accounts/{rosa.id}/password-resets"),
        admin.post("/api/v1/workshops", json={"name": "Este", "owner_username": "luis"}),
    ]

    passwords = [answer.json()["temporary_password"] for answer in answers]
    log = capsys.readouterr().out
    wal = settings.database_path.with_name(settings.database_path.name + "-wal")
    stored = settings.database_path.read_bytes() + wal.read_bytes()
    assert log.count("http_request") == 4
    assert b"lola" in stored
    for password in passwords:
        assert password not in log
        assert password.encode() not in stored


def test_temporary_password_is_hidden_when_it_is_printed(
    app_container: Container, paco: Account
) -> None:
    """SEC-R001, aunque alguien la registre por descuido."""
    password = app_container.accounts.create(_principal(paco), "lola", Role.USER)
    answer = TemporaryPasswordResponse(
        temporary_password=password.text, temporary_password_expires_at=password.expires_at
    )

    assert "lola" in f"{password}"
    assert password.text not in f"{password} {answer}"


# --- Sin IA y sin internet


def test_everything_works_without_internet(
    signed_in: Callable[..., TestClient], ana: Account, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-301. La IA ya esta desactivada en `settings`."""

    def unreachable(*_: object, **__: object) -> None:
        raise socket.gaierror("sin internet")

    monkeypatch.setattr(socket, "getaddrinfo", unreachable)
    admin = signed_in(ana.username)
    body = {"name": "Este", "owner_username": "luis"}
    temporary = admin.post("/api/v1/workshops", json=body).json()["temporary_password"]
    luis = signed_in("luis", temporary)
    change = {"current_password": temporary, "new_password": NEW_PASSWORD}

    answers = [
        luis.put("/api/v1/accounts/me/password", json=change),
        luis.post("/api/v1/accounts", json={"username": "lola"}),
        luis.get("/api/v1/accounts"),
        luis.delete("/api/v1/sessions/current"),
    ]

    assert [answer.status_code for answer in answers] == [204, 201, 200, 204]
