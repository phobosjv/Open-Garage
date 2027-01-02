"""Composicion de `obd`, los codigos de averia (ARCH-R005).

Va aparte porque container.py no cabia en 400 lineas. Container la hereda: sigue habiendo uno solo.
"""

from __future__ import annotations

from functools import cached_property, partial

from sqlalchemy.orm import Session, sessionmaker

from app.contexts.obd.adapters.repositories import obd_transaction
from app.contexts.obd.ports.repositories import ObdTransaction
from app.platform.db import unit_of_work


class ObdProviders:
    @property
    def session_factory(self) -> sessionmaker[Session]:
        """Lo da Container: la misma base de datos que los demas contextos."""
        raise NotImplementedError

    @cached_property
    def obd_transaction(self) -> ObdTransaction:
        return obd_transaction(partial(unit_of_work, self.session_factory))

    @cached_property
    def obd_reading(self) -> ObdTransaction:
        return obd_transaction(self.session_factory)
