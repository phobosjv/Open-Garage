"""Identificadores opacos. Nada de logica derivada de su valor."""

from __future__ import annotations

import uuid


def new_id() -> str:
    return str(uuid.uuid4())
