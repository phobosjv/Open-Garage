"""La sesion en las peticiones HTTP: quien las hace y su cookie (SEC-R002, SEC-R005).

Vale para todos los contextos. Quien comprueba la sesion es `identity`.
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Request
from starlette.datastructures import MutableHeaders
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.shared.principal import Principal, Role

SESSION_COOKIE = "session"

_PENDING = "session_cookie"


def current_principal(request: Request) -> Principal:
    """En una ruta que no exija sesion falla: mejor un error que dejar pasar."""
    principal: Principal = request.state.principal
    return principal


def require_role(*roles: Role) -> Callable[[Request], Principal]:
    """El `Principal` de la peticion, o un 403 si su rol no es uno de estos."""

    def guard(request: Request) -> Principal:
        principal = current_principal(request)
        principal.require_role(*roles)
        return principal

    return guard


def send_session_cookie(request: Request, token: str) -> None:
    setattr(request.state, _PENDING, token)


def delete_session_cookie(request: Request) -> None:
    setattr(request.state, _PENDING, "")


class SessionCookieMiddleware:
    """Unico lugar que escribe la cookie, sea cual sea la respuesta.

    FastAPI solo anade cabeceras cuando la ruta devuelve datos. Con un fichero o un error,
    la cookie renovada se perderia.
    """

    def __init__(self, app: ASGIApp, *, secure: bool, max_age: int) -> None:
        self._app = app
        self._secure = secure
        self._max_age = max_age

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        state = scope.setdefault("state", {})

        async def send_with_cookie(message: Message) -> None:
            if message["type"] == "http.response.start" and _PENDING in state:
                MutableHeaders(scope=message).append("Set-Cookie", self._header(state[_PENDING]))
            await send(message)

        await self._app(scope, receive, send_with_cookie)

    def _header(self, token: str) -> str:
        """Al borrarla lleva los mismos atributos. Si no, el navegador podria conservarla."""
        response = Response()
        response.set_cookie(
            SESSION_COOKIE,
            token,
            max_age=self._max_age if token else 0,
            httponly=True,
            samesite="lax",
            secure=self._secure,
        )
        return response.headers["Set-Cookie"]
