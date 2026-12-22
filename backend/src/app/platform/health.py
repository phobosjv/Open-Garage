"""Comprobaciones de estado (FND-R007).

No exigen sesion, asi que solo dicen que falla, nunca por que: el motivo queda en el
registro.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from http import HTTPStatus
from pathlib import Path

from fastapi import APIRouter
from sqlalchemy import Engine
from starlette.responses import JSONResponse

from app.platform.logging import get_logger
from app.platform.migrations import current_revision, head_revision

Check = Callable[[], None]


def check_database(engine: Engine) -> None:
    if current_revision(engine) != head_revision():
        raise RuntimeError("la base de datos no esta en la ultima migracion")


def check_storage(storage_root: Path) -> None:
    storage_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryFile(dir=storage_root) as probe:
        probe.write(b"ok")


def _passes(name: str, check: Check) -> bool:
    try:
        check()
    except Exception:
        get_logger("health").exception("health_check_failed", check=name)
        return False
    return True


def create_health_router(checks: dict[str, Check]) -> APIRouter:
    router = APIRouter(prefix="/health", tags=["sistema"])

    @router.get("")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @router.get("/ready")
    def ready() -> JSONResponse:
        results = {name: _passes(name, check) for name, check in checks.items()}
        healthy = all(results.values())
        return JSONResponse(
            {
                "status": "ok" if healthy else "error",
                "checks": {name: "ok" if passed else "error" for name, passed in results.items()},
            },
            status_code=HTTPStatus.OK if healthy else HTTPStatus.SERVICE_UNAVAILABLE,
        )

    return router
