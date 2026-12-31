"""En que migracion esta la base principal (SYS-R005)."""

from __future__ import annotations

from sqlalchemy import Engine

from app.platform.migrations import current_revision, head_revision


class AlembicRevision:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def current(self) -> str | None:
        return current_revision(self._engine)

    def latest(self) -> str | None:
        """La ultima que trae este servidor, aunque la base no este en ella."""
        return head_revision()
