"""Lo que `ops` necesita de las cuentas. Lo cumple `identity` y lo une container.py (ARCH-R002)."""

from __future__ import annotations

from typing import Protocol

from app.shared.principal import Principal


class PasswordCheck(Protocol):
    def confirm_password(self, actor: Principal, password: str) -> bool:
        """Si es la contrasena de quien lo pide (OPS-R008).

        Cuenta como un intento de entrar: tras demasiados fallos, TooManyAttemptsError (SEC-R004).
        """
