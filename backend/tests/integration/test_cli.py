"""Comandos del servidor: crear un administrador y recuperar su contrasena (IDN-R004)."""

from __future__ import annotations

import getpass
import io
import os
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from identity_support import NEW_PASSWORD, PASSWORD, WRONG_PASSWORD, SpyHasher
from sqlalchemy import text

from app.cli import main
from app.container import Container
from app.contexts.identity.domain.account import Account
from app.contexts.identity.domain.workshop import Workshop
from app.contexts.identity.ports.repositories import IdentityTransaction
from app.platform.audit import SqlAuditLog
from app.shared.principal import Role

SRC = Path(__file__).resolve().parents[2] / "src"

NewBrowser = Callable[[], TestClient]
Typing = Callable[[Sequence[str], Sequence[str]], None]


@pytest.fixture
def typing(monkeypatch: pytest.MonkeyPatch) -> Typing:
    """Lo que escribe la persona. Lo de `input` se ve en la pantalla; lo de `getpass`, no."""

    def answers(visible: Sequence[str], hidden: Sequence[str]) -> None:
        shown, secret = iter(visible), iter(hidden)
        monkeypatch.setattr("builtins.input", lambda _prompt: next(shown))
        monkeypatch.setattr("app.cli.getpass", lambda _prompt: next(secret))

    return answers


def _log_in(browser: TestClient, password: str) -> Response:
    credentials = {"username": "ana", "password": password}
    return browser.post("/api/v1/sessions", json=credentials)


def _enter(browser: TestClient, username: str) -> Response:
    return browser.post("/api/v1/sessions", json={"username": username, "password": PASSWORD})


def _rows(container: Container, query: str) -> list[tuple[object, ...]]:
    with container.session_factory() as session:
        return [tuple(row) for row in session.execute(text(query))]


def _saved(container: Container) -> dict[str, list[tuple[object, ...]]]:
    tables = ("workshop", "account", "audit_log")
    return {table: _rows(container, f"SELECT * FROM {table} ORDER BY id") for table in tables}


def test_first_admin_can_log_in(
    app_container: Container,
    new_browser: NewBrowser,
    typing: Typing,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """AC-001."""
    typing(["Taller Norte", "Ana "], [PASSWORD, PASSWORD])

    assert main(["create-admin"], app_container) == 0

    screen = capsys.readouterr()
    assert "«ana»" in screen.out
    assert PASSWORD not in screen.out + screen.err
    entering = _log_in(new_browser(), PASSWORD)
    assert entering.status_code == 201
    assert entering.json()["account"]["role"] == "admin"
    assert entering.json()["workshop"]["name"] == "Taller Norte"
    assert not entering.json()["must_change_password"]


@pytest.mark.usefixtures("paco")
@pytest.mark.parametrize(
    ("workshop", "username", "passwords", "reason"),
    [
        ("Taller Norte", "ana", (PASSWORD, NEW_PASSWORD), "Las contraseñas no coinciden"),
        ("Taller Norte", "ana", ("once letras", "once letras"), "al menos 12 caracteres"),
        ("Taller Norte", "a", (PASSWORD, PASSWORD), "El nombre de usuario debe tener"),
        ("Taller Norte", "paco", (PASSWORD, PASSWORD), "Ese nombre de usuario no está disponible"),
        ("Taller Sur", "ana", (PASSWORD, PASSWORD), "Ya hay un taller con ese nombre"),
        ("Taller Mu\udcf1oz", "ana", (PASSWORD, PASSWORD), "UTF-8"),
    ],
    ids=["different", "short", "bad_name", "taken_name", "taken_workshop", "wrong_encoding"],
)
def test_admin_is_not_created_if_something_is_wrong(
    app_container: Container,
    typing: Typing,
    capsys: pytest.CaptureFixture[str],
    workshop: str,
    username: str,
    passwords: tuple[str, str],
    reason: str,
) -> None:
    """AC-212."""
    before = _saved(app_container)
    typing([workshop, username], passwords)

    assert main(["create-admin"], app_container) == 1

    screen = capsys.readouterr()
    assert reason in screen.err
    assert "No se ha guardado nada" in screen.err
    assert not [password for password in passwords if password in screen.out + screen.err]
    assert _saved(app_container) == before


def test_forgotten_admin_password_is_replaced(
    app_container: Container, new_browser: NewBrowser, typing: Typing
) -> None:
    """AC-009."""
    app_container.admin_accounts.create("Taller Norte", "ana", PASSWORD)
    browser = new_browser()
    assert _log_in(browser, PASSWORD).status_code == 201
    for _ in range(5):
        _log_in(new_browser(), WRONG_PASSWORD)
    assert _log_in(new_browser(), PASSWORD).status_code == 429

    typing(["Ana "], [NEW_PASSWORD, NEW_PASSWORD])
    assert main(["reset-admin-password"], app_container) == 0

    assert browser.get("/api/v1/sessions/current").status_code == 401
    entering = _log_in(browser, NEW_PASSWORD)
    assert entering.status_code == 201
    assert not entering.json()["must_change_password"]
    assert _log_in(new_browser(), PASSWORD).status_code == 401


@pytest.mark.usefixtures("paco")
@pytest.mark.parametrize(
    ("username", "password", "reason"),
    [
        ("paco", NEW_PASSWORD, "No hay ninguna cuenta de administrador con ese nombre"),
        ("nadie", NEW_PASSWORD, "No hay ninguna cuenta de administrador con ese nombre"),
        ("ana", "once letras", "al menos 12 caracteres"),
    ],
    ids=["owner", "unknown", "short"],
)
def test_password_is_not_changed_if_something_is_wrong(
    app_container: Container,
    typing: Typing,
    capsys: pytest.CaptureFixture[str],
    username: str,
    password: str,
    reason: str,
) -> None:
    """AC-213."""
    app_container.admin_accounts.create("Taller Norte", "ana", PASSWORD)
    before = _saved(app_container)
    typing([username], [password, password])

    assert main(["reset-admin-password"], app_container) == 1

    assert reason in capsys.readouterr().err
    assert _saved(app_container) == before


def test_owner_is_made_admin_in_their_own_workshop(
    app_container: Container,
    new_browser: NewBrowser,
    typing: Typing,
    capsys: pytest.CaptureFixture[str],
    paco: Account,
) -> None:
    """AC-010. No pide ninguna contrasena: con `getpass` fallaria."""
    browser = new_browser()
    assert _enter(browser, "paco").status_code == 201
    typing(["Paco ", " Sí"], [])

    assert main(["grant-admin"], app_container) == 0

    assert "«paco», del taller «Taller Sur»" in capsys.readouterr().out
    assert browser.get("/api/v1/sessions/current").status_code == 401
    entering = _enter(browser, "paco")
    assert entering.status_code == 201
    assert entering.json()["account"]["role"] == "admin"
    assert entering.json()["workshop"]["name"] == "Taller Sur"


@pytest.fixture
def cannot_be_admin(
    identity: IdentityTransaction, add_account: Callable[..., Account], paco: Account, ana: Account
) -> None:
    """`lola` es `user`; `rosa`, responsable desactivada; `marta`, de un taller desactivado."""
    add_account(paco.workshop_id, "lola")
    rosa = add_account(paco.workshop_id, "rosa", Role.OWNER)
    closed = replace(Workshop.create("Taller Este", paco.created_at), is_active=False)
    with identity() as store:
        store.accounts.update(replace(rosa, is_active=False))
        store.workshops.add(closed)
    add_account(closed.id, "marta", Role.OWNER)


@pytest.mark.usefixtures("cannot_be_admin")
@pytest.mark.parametrize(
    ("username", "answer", "reason"),
    [
        ("lola", "sí", "Solo se puede hacer administrador a un responsable"),
        ("ana", "sí", "Esa cuenta ya es de administrador"),
        ("rosa", "sí", "Esa cuenta está desactivada"),
        ("marta", "sí", "Su taller está desactivado"),
        ("nadie", "sí", "No hay ninguna cuenta con ese nombre"),
        ("paco", "no", "Cancelado"),
    ],
    ids=["user", "admin", "deactivated", "closed_workshop", "unknown", "not_confirmed"],
)
def test_nobody_is_made_admin_if_something_is_wrong(
    app_container: Container,
    typing: Typing,
    capsys: pytest.CaptureFixture[str],
    username: str,
    answer: str,
    reason: str,
) -> None:
    """AC-217."""
    before = _saved(app_container)
    typing([username, answer], [])

    assert main(["grant-admin"], app_container) == 1

    screen = capsys.readouterr()
    assert reason in screen.err
    assert "No se ha guardado nada" in screen.err
    assert _saved(app_container) == before


def test_made_admin_is_recorded_without_an_author(app_container: Container, paco: Account) -> None:
    """AC-010."""
    app_container.admin_accounts.make_admin("paco")

    columns = "action, target_id, actor_account_id, workshop_id"
    assert _rows(app_container, f"SELECT {columns} FROM audit_log") == [
        ("account.made_admin", paco.id, None, paco.workshop_id),
    ]


def test_nobody_is_made_admin_if_it_cannot_be_recorded(
    app_container: Container, monkeypatch: pytest.MonkeyPatch, paco: Account
) -> None:
    """IDN-R013."""

    def fail(*_: object) -> None:
        raise RuntimeError("fallo simulado")

    before = _saved(app_container)
    monkeypatch.setattr(SqlAuditLog, "record", fail)

    with pytest.raises(RuntimeError):
        app_container.admin_accounts.make_admin("paco")

    assert _saved(app_container) == before


@pytest.mark.parametrize("command", ["create-admin", "reset-admin-password"])
def test_password_is_not_asked_if_it_would_be_seen(
    app_container: Container,
    typing: Typing,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
) -> None:
    """AC-214. `fallback_getpass` es lo que usa Python cuando no hay terminal."""
    app_container.admin_accounts.create("Taller Sur", "ana", PASSWORD)
    before = _saved(app_container)
    typing(["Ana", "ana"], [])
    monkeypatch.setattr("app.cli.getpass", getpass.fallback_getpass)
    monkeypatch.setattr("sys.stdin", io.StringIO(f"{NEW_PASSWORD}\n{NEW_PASSWORD}\n"))

    assert main([command], app_container) == 1

    assert "terminal" in capsys.readouterr().err
    assert _saved(app_container) == before


@pytest.mark.parametrize("reaction", [KeyboardInterrupt, EOFError])
def test_command_can_be_cancelled(
    app_container: Container,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    reaction: type[BaseException],
) -> None:
    def cancel(_prompt: str) -> str:
        raise reaction

    monkeypatch.setattr("builtins.input", cancel)

    assert main(["create-admin"], app_container) == 1
    assert "Cancelado" in capsys.readouterr().err


def test_commands_are_recorded_without_an_author(app_container: Container) -> None:
    """DATA-R009."""
    ana = app_container.admin_accounts.create("Taller Norte", "ana", PASSWORD)
    app_container.admin_accounts.reset_password("ana", NEW_PASSWORD)

    at = "2026-12-22 10:00:00.000000"
    columns = "action, target_id, actor_account_id, workshop_id, occurred_at"
    assert _rows(app_container, f"SELECT {columns} FROM audit_log ORDER BY action") == [
        ("account.created", ana.id, None, ana.workshop_id, at),
        ("account.password_reset", ana.id, None, ana.workshop_id, at),
        ("workshop.created", ana.workshop_id, None, ana.workshop_id, at),
    ]


def test_nothing_is_saved_if_it_cannot_be_recorded(
    app_container: Container, monkeypatch: pytest.MonkeyPatch
) -> None:
    """IDN-R013."""

    def fail(*_: object) -> None:
        raise RuntimeError("fallo simulado")

    app_container.admin_accounts.create("Taller Norte", "ana", PASSWORD)
    before = _saved(app_container)
    monkeypatch.setattr(SqlAuditLog, "record", fail)

    with pytest.raises(RuntimeError):
        app_container.admin_accounts.create("Taller Este", "luis", PASSWORD)
    with pytest.raises(RuntimeError):
        app_container.admin_accounts.reset_password("ana", NEW_PASSWORD)

    assert _saved(app_container) == before


def test_others_can_write_while_the_password_is_processed(
    app_container: Container, identity: IdentityTransaction, hasher: SpyHasher, paco: Account
) -> None:
    """PERS-R002: Argon2id tarda, y nunca con una transaccion abierta."""
    writes = []

    def meanwhile() -> None:
        with identity() as store:
            store.accounts.update(paco)
        writes.append(paco)

    hasher.meanwhile = meanwhile

    app_container.admin_accounts.create("Taller Norte", "ana", PASSWORD)
    app_container.admin_accounts.reset_password("ana", NEW_PASSWORD)

    assert len(writes) == 2


def test_help_works_without_any_configuration(tmp_path: Path) -> None:
    """Tambien comprueba que se ejecuta como dice el README."""
    env = {name: value for name, value in os.environ.items() if name != "SECRET_KEY"}

    result = subprocess.run(
        [sys.executable, "-m", "app.cli", "--help"],
        cwd=tmp_path,
        env=env | {"PYTHONPATH": str(SRC)},
        capture_output=True,
        text=True,
        check=True,
    )

    assert "create-admin" in result.stdout
    assert "reset-admin-password" in result.stdout
    assert "grant-admin" in result.stdout
