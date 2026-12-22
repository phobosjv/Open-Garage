"""Composicion e inyeccion de dependencias (ARCH-R005).

Unico lugar donde se decide que implementacion concreta satisface cada puerto.
Sin service locator ni singletons ocultos: las dependencias se construyen aqui
y se pasan explicitamente a los casos de uso.
"""

from __future__ import annotations

from functools import cached_property

from sqlalchemy import Engine

from app.config import Settings
from app.platform.db import create_db_engine


class Container:
    """Contenedor de dependencias. Cada contexto anade aqui sus proveedores."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @cached_property
    def engine(self) -> Engine:
        return create_db_engine(self.settings.database_url, self.settings.database_path.parent)
