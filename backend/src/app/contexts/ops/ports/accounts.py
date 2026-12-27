"""Lo que `ops` necesita de las cuentas y del registro. Lo une container.py (ARCH-R002)."""

from __future__ import annotations

from typing import Protocol

from app.shared.audit import AuditEntry
from app.shared.principal import Principal


class PasswordCheck(Protocol):
    def confirm_password(self, actor: Principal, password: str) -> bool:
        """Si es la contrasena de quien lo pide (OPS-R008).

        Cuenta como un intento de entrar: tras demasiados fallos, TooManyAttemptsError (SEC-R004).
        """


class Sessions(Protocol):
    """Lo cumple `identity`."""

    def close_all_sessions(self) -> None:
        """Las de todas las cuentas, en la base ya restaurada (OPS-R009)."""


class InstallLog(Protocol):
    """`audit_log`, en la base principal (OPS-R014)."""

    def record(self, entry: AuditEntry) -> None:
        """En su propia transaccion."""
