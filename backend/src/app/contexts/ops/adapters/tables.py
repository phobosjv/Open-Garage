"""Tablas de `ops` en la base principal.

Solo el latido del worker: lo demas de las copias va en `estado.db`, junto a ellas (OPS-R011). No
lleva taller: es de toda la instalacion.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Mapped, mapped_column

from app.platform.db import Base


class ServiceHeartbeatRow(Base):
    __tablename__ = "service_heartbeat"

    service: Mapped[str] = mapped_column(primary_key=True)
    beat_at: Mapped[datetime]
