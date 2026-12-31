"""Tablas de `identity`.

`session` y `login_attempt` no llevan taller: son datos de acceso, no datos del taller. Tampoco
`installation`, que es de toda la instalacion.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.platform.db import Base


class WorkshopRow(Base):
    __tablename__ = "workshop"

    id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)
    is_active: Mapped[bool]
    created_at: Mapped[datetime]


class AccountRow(Base):
    __tablename__ = "account"
    __table_args__ = (CheckConstraint("role IN ('admin', 'owner', 'user')", name="role"),)

    id: Mapped[str] = mapped_column(primary_key=True)
    workshop_id: Mapped[str] = mapped_column(ForeignKey("workshop.id"), index=True)
    username: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    role: Mapped[str]
    is_active: Mapped[bool]
    temporary_password_expires_at: Mapped[datetime | None]
    created_at: Mapped[datetime]


class SessionRow(Base):
    __tablename__ = "session"

    token_hash: Mapped[str] = mapped_column(primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("account.id"), index=True)
    created_at: Mapped[datetime]
    expires_at: Mapped[datetime]


class LoginAttemptRow(Base):
    __tablename__ = "login_attempt"

    username_hash: Mapped[str] = mapped_column(primary_key=True)
    failures: Mapped[int]
    last_attempt_at: Mapped[datetime]


class InstallationRow(Base):
    """Una sola fila, que crea la migracion."""

    __tablename__ = "installation"
    __table_args__ = (
        CheckConstraint("id = 1", name="one_row"),
        CheckConstraint("(logo_path IS NULL) = (icon_path IS NULL)", name="logo_with_icon"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    logo_path: Mapped[str | None]
    icon_path: Mapped[str | None]
    updated_at: Mapped[datetime]
