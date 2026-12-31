"""El nombre de la aplicacion y su logo: que se admite y quien los cambia (IDN-R017, IDN-R019)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest

from app.contexts.identity.domain.installation import (
    DEFAULT_NAME,
    MAX_LOGO_BYTES,
    Installation,
    InvalidLogoError,
    LogoNotFoundError,
    LogoTooHeavyError,
    check_logo_size,
)
from app.shared.errors import FileTooLargeError, PermissionDeniedError, ValidationError
from app.shared.principal import Principal, Role

BEFORE = datetime(2026, 12, 30, 10, 0, tzinfo=UTC)
NOW = BEFORE + timedelta(days=1)
ADMIN = Principal(account_id="admin", workshop_id="taller-del-admin", role=Role.ADMIN)
ORIGINAL = Installation(name=DEFAULT_NAME, updated_at=BEFORE)
WITH_LOGO = Installation(
    name=DEFAULT_NAME, updated_at=BEFORE, logo_path="aa/bb/logo.png", icon_path="cc/dd/icono.png"
)
NAME_MESSAGE = "Escribe un nombre de 1 a 40 caracteres, en una sola línea"

Change = Callable[[Installation, Principal], Installation]
CHANGES: dict[str, Change] = {
    "rename": lambda installation, actor: installation.renamed_by(actor, "Otro", NOW),
    "set_logo": lambda installation, actor: installation.with_logo_by(actor, "a.png", "b.png", NOW),
    "remove_logo": lambda installation, actor: installation.without_logo_by(actor, NOW),
}


def test_a_new_installation_is_called_open_garage() -> None:
    """AC-117: lo que crea la migracion."""
    assert DEFAULT_NAME == "Open Garage"
    assert (ORIGINAL.logo_path, ORIGINAL.icon_path) == (None, None)


@pytest.mark.parametrize("name", ["T", "Talleres Ruiz", "ñ" * 40, "Con\ttabulador"])
def test_admin_renames_it(name: str) -> None:
    """AC-116: sin los espacios de alrededor."""
    renamed = ORIGINAL.renamed_by(ADMIN, f"  {name} ", NOW)

    assert renamed == Installation(name=name, updated_at=NOW)


def test_same_name_changes_nothing() -> None:
    assert ORIGINAL.renamed_by(ADMIN, f" {DEFAULT_NAME} ", NOW) is ORIGINAL


@pytest.mark.parametrize(
    "name",
    ["", "   ", "a" * 41, "Talleres\nRuiz", "Talleres\r\nRuiz", "Talleres\u2028Ruiz"],
    ids=["empty", "blank", "41", "newline", "crlf", "line_separator"],
)
def test_invalid_name_is_rejected(name: str) -> None:
    """AC-221."""
    with pytest.raises(ValidationError) as rejected:
        ORIGINAL.renamed_by(ADMIN, name, NOW)

    assert (rejected.value.message, rejected.value.details) == (NAME_MESSAGE, {"fields": ["name"]})


def test_admin_sets_and_removes_the_logo() -> None:
    """IDN-R019: el logo y su icono van siempre juntos."""
    with_logo = ORIGINAL.with_logo_by(ADMIN, "aa/bb/logo.png", "cc/dd/icono.png", BEFORE)
    without = with_logo.without_logo_by(ADMIN, NOW)

    assert with_logo == WITH_LOGO
    assert without == Installation(name=DEFAULT_NAME, updated_at=NOW)


@pytest.mark.parametrize("role", [Role.OWNER, Role.USER])
@pytest.mark.parametrize("change", CHANGES.values(), ids=CHANGES.keys())
def test_only_the_admin_changes_it(role: Role, change: Change) -> None:
    """AC-218."""
    actor = Principal(account_id="otra", workshop_id="taller-del-admin", role=role)

    with pytest.raises(PermissionDeniedError):
        change(WITH_LOGO, actor)


@pytest.mark.parametrize("size", [(512, 512), (512, 1), (1, 512), (1, 1)])
def test_logo_of_up_to_512_px(size: tuple[int, int]) -> None:
    check_logo_size(*size)


@pytest.mark.parametrize("size", [(513, 100), (100, 513), (30_000, 30_000)])
def test_bigger_logo_is_rejected(size: tuple[int, int]) -> None:
    """AC-219 y AC-220."""
    with pytest.raises(InvalidLogoError) as rejected:
        check_logo_size(*size)

    message = "El logo tiene que ser un PNG de como mucho 512 px de lado"
    assert (rejected.value.code, rejected.value.message) == ("validation_error", message)


def test_heavy_logo_asks_for_a_simpler_image() -> None:
    """AC-219: el limite es 1 MB, y el mensaje no habla de megas."""
    error = LogoTooHeavyError()

    assert isinstance(error, FileTooLargeError)
    assert error.code == "file_too_large"
    assert error.message == "El logo ocupa demasiado. Prueba con una imagen más sencilla"
    assert error.details == {"max_upload_mb": 1}
    assert MAX_LOGO_BYTES == 1024**2


def test_missing_logo() -> None:
    error = LogoNotFoundError()

    assert (error.code, error.message) == ("not_found", "No hay logo")
