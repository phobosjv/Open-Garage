"""Sesion abierta en un navegador, que se prolonga con el uso (IDN-R014)."""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

LIFETIME = timedelta(days=30)
# Prolongarla en cada peticion obligaria a escribir en la base de datos en todas.
EXTEND_EVERY = timedelta(days=1)

TOKEN_BYTES = 32


def new_token() -> str:
    """Lo que va en la cookie. Aqui solo se guarda su huella (IDN-R011)."""
    return secrets.token_urlsafe(TOKEN_BYTES)


@dataclass(frozen=True, kw_only=True)
class Session:
    account_id: str
    created_at: datetime
    expires_at: datetime
    token_hash: str = field(repr=False)

    @classmethod
    def opened(cls, account_id: str, token_hash: str, now: datetime) -> Session:
        return cls(
            account_id=account_id,
            created_at=now,
            expires_at=now + LIFETIME,
            token_hash=token_hash,
        )

    def is_expired(self, now: datetime) -> bool:
        return now >= self.expires_at

    def should_be_extended(self, now: datetime) -> bool:
        last_extended_at = self.expires_at - LIFETIME
        return now - last_extended_at >= EXTEND_EVERY

    def extended(self, now: datetime) -> Session:
        return replace(self, expires_at=now + LIFETIME)
