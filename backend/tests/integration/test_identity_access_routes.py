"""Entrar, salir y cambiar la contrasena, por HTTP."""

from __future__ import annotations

from collections.abc import Callable
from http.cookies import SimpleCookie

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from identity_support import NEW_PASSWORD, PASSWORD, WRONG_PASSWORD, SpyHasher

from app.container import Container
from app.contexts.identity.adapters.access_routes import LoginRequest, PasswordChangeRequest
from app.contexts.identity.domain.account import Account
from app.main import create_app

NewBrowser = Callable[[], TestClient]

SESSIONS = "/api/v1/sessions"
CURRENT = "/api/v1/sessions/current"
OWN_PASSWORD = "/api/v1/accounts/me/password"
COOKIE = {"path": "/", "httponly": True, "secure": True, "samesite": "lax", "max-age": "2592000"}


def _log_in(browser: TestClient, password: str = PASSWORD, username: str = "paco") -> Response:
    return browser.post(SESSIONS, json={"username": username, "password": password})


def _change_password(browser: TestClient, current: str, new: str) -> Response:
    return browser.put(OWN_PASSWORD, json={"current_password": current, "new_password": new})


def _cookie(response: Response) -> tuple[str, dict[str, object]]:
    cookie = SimpleCookie(response.headers["Set-Cookie"])["session"]
    return cookie.value, {name: value for name, value in cookie.items() if value}


def _error(response: Response) -> tuple[int, str, dict[str, object]]:
    error = response.json()["error"]
    return response.status_code, error["code"], error["details"]


def test_logging_in_returns_who_you_are_and_the_cookie(
    new_browser: NewBrowser, paco: Account
) -> None:
    """AC-002."""
    browser = new_browser()

    entering = _log_in(browser)

    assert entering.status_code == 201
    assert entering.json() == {
        "account": {"id": paco.id, "username": "paco", "role": "owner"},
        "workshop": {"id": paco.workshop_id, "name": "Taller Sur"},
        "must_change_password": False,
    }
    assert _cookie(entering)[1] == COOKIE
    current = browser.get(CURRENT)
    assert (current.status_code, current.json()) == (200, entering.json())


@pytest.mark.usefixtures("paco")
def test_cookie_can_be_sent_without_https_if_configured(container: Container) -> None:
    container.settings.session_cookie_secure = False
    browser = TestClient(create_app(container=container))

    assert "secure" not in _cookie(_log_in(browser))[1]


@pytest.mark.usefixtures("paco")
def test_logging_out_closes_the_session_and_deletes_the_cookie(new_browser: NewBrowser) -> None:
    """AC-003."""
    browser = new_browser()
    token, _ = _cookie(_log_in(browser))

    leaving = browser.delete(CURRENT)
    again = browser.get(CURRENT, headers={"Cookie": f"session={token}"})

    assert (leaving.status_code, leaving.content) == (204, b"")
    assert _error(again) == (401, "unauthenticated", {})
    deleted = ("", COOKIE | {"max-age": "0"})
    assert (_cookie(leaving), _cookie(again)) == (deleted, deleted)


@pytest.mark.usefixtures("paco")
def test_logging_in_again_closes_the_previous_session(new_browser: NewBrowser) -> None:
    browser = new_browser()
    first, _ = _cookie(_log_in(browser))

    _log_in(browser)

    assert browser.get(CURRENT).status_code == 200
    old = new_browser().get(CURRENT, headers={"Cookie": f"session={first}"})
    assert old.status_code == 401


@pytest.mark.usefixtures("paco")
def test_changing_the_password_renews_this_browser_and_closes_the_others(
    new_browser: NewBrowser,
) -> None:
    """AC-007."""
    phone, laptop = new_browser(), new_browser()
    before, _ = _cookie(_log_in(phone))
    _log_in(laptop)

    changing = _change_password(phone, PASSWORD, NEW_PASSWORD)

    after, attributes = _cookie(changing)
    assert (changing.status_code, changing.content) == (204, b"")
    assert after != before
    assert attributes == COOKIE
    assert phone.get(CURRENT).status_code == 200
    assert laptop.get(CURRENT).status_code == 401
    assert _log_in(laptop).status_code == 401
    assert _log_in(laptop, NEW_PASSWORD).status_code == 201


@pytest.mark.usefixtures("paco")
@pytest.mark.parametrize("username", ["paco", "nadie"])
def test_failed_login_says_the_same_and_then_makes_you_wait(
    new_browser: NewBrowser, username: str
) -> None:
    """AC-103, AC-104 y AC-201."""
    browser = new_browser()

    failed = [_log_in(browser, WRONG_PASSWORD, username) for _ in range(5)]
    waiting = _log_in(browser, PASSWORD, username)

    message = "Usuario o contraseña incorrectos. Si no la recuerdas, pide que te la restablezcan."
    error = {"code": "invalid_credentials", "message": message, "details": {}}
    assert {answer.status_code for answer in failed} == {401}
    assert [answer.json() for answer in failed] == [{"error": error}] * 5
    assert _error(waiting) == (429, "too_many_attempts", {"retry_after_seconds": 60})
    assert waiting.headers["Retry-After"] == "60"


@pytest.mark.usefixtures("paco")
def test_failed_login_keeps_the_session_that_was_open(new_browser: NewBrowser) -> None:
    browser = new_browser()
    _log_in(browser)

    failed = _log_in(browser, WRONG_PASSWORD)

    assert "Set-Cookie" not in failed.headers
    assert browser.get(CURRENT).status_code == 200


@pytest.mark.usefixtures("paco")
@pytest.mark.parametrize(
    ("current", "new", "field"),
    [
        (WRONG_PASSWORD, NEW_PASSWORD, "body.current_password"),
        (PASSWORD, "once letras", "body.new_password"),
        (PASSWORD, PASSWORD, "body.new_password"),
    ],
)
def test_rejected_password_change_names_the_field_and_keeps_the_session(
    new_browser: NewBrowser, current: str, new: str, field: str
) -> None:
    """AC-207."""
    browser = new_browser()
    _log_in(browser)

    rejected = _change_password(browser, current, new)

    assert _error(rejected) == (422, "validation_error", {"fields": [field]})
    assert not {current, new} & set(rejected.text.split('"'))
    assert browser.get(CURRENT).status_code == 200


@pytest.mark.usefixtures("paco")
def test_longest_password_is_accepted_from_any_keyboard(new_browser: NewBrowser) -> None:
    """Cada ñ codificada en dos piezas: 128 letras llegan como 256."""
    longest = "n\u0303" * 128
    browser = new_browser()
    _log_in(browser)

    assert _change_password(browser, PASSWORD, longest).status_code == 204
    assert _log_in(browser, longest).status_code == 201


@pytest.mark.usefixtures("paco")
@pytest.mark.parametrize(
    ("body", "field"),
    [
        ('{"username": "paco"}', "body.password"),
        ('{"username": "paco", "password": "x", "workshop_id": "1"}', "body.workshop_id"),
        ('{"username": "%s", "password": "x"}' % ("a" * 513), "body.username"),
        ('{"username": "paco", "password": "%s"}' % ("a" * 513), "body.password"),
        (r'{"username": "\ud800", "password": "x"}', "body.username"),
        (r'{"username": "paco", "password": "\ud800"}', "body.password"),
    ],
    ids=["missing", "extra", "long_name", "long_password", "broken_name", "broken_password"],
)
def test_malformed_login_is_rejected_without_checking_anything(
    new_browser: NewBrowser, hasher: SpyHasher, body: str, field: str
) -> None:
    browser = new_browser()

    rejected = browser.post(SESSIONS, content=body, headers={"Content-Type": "application/json"})

    assert _error(rejected) == (422, "validation_error", {"fields": [field]})
    assert hasher.checked == []
    assert _log_in(browser).status_code == 201
    assert len(hasher.checked) == 1


def test_passwords_are_hidden_when_the_request_is_printed() -> None:
    """SEC-R001, aunque alguien la registre por descuido."""
    entering = LoginRequest(username="paco", password=PASSWORD)
    changing = PasswordChangeRequest(current_password=PASSWORD, new_password=NEW_PASSWORD)

    printed = f"{entering!r} {changing!r}"

    assert "paco" in printed
    assert PASSWORD not in printed
    assert NEW_PASSWORD not in printed


@pytest.mark.usefixtures("paco")
def test_nothing_secret_reaches_the_log(
    new_browser: NewBrowser, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-210."""
    typed_by_mistake = "otra-contrasena-en-mal-sitio"
    browser = new_browser()
    before, _ = _cookie(_log_in(browser))
    failed = _log_in(browser, WRONG_PASSWORD, typed_by_mistake)
    after, _ = _cookie(_change_password(browser, PASSWORD, NEW_PASSWORD))

    log = capsys.readouterr().out
    secrets = (PASSWORD, NEW_PASSWORD, WRONG_PASSWORD, typed_by_mistake, before, after)
    assert [secret for secret in secrets if secret in log] == []
    failure = next(line for line in log.splitlines() if "login_failed" in line)
    assert failed.headers["X-Request-ID"] in failure
