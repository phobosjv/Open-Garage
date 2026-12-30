"""Las dos fechas de un documento, por HTTP y en la base de datos (DOC-R017). Todo es inventado."""

from __future__ import annotations

import sqlite3
from contextlib import closing

import pytest
from alembic import command
from alembic.config import Config
from documents_support import Saved, a_pdf, assert_refused, on_disk, upload, uploaded, url
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.config import Settings
from app.container import Container
from app.platform.db import unit_of_work
from app.platform.migrations import ALEMBIC_DIR

ITV = {"issued_on": "2026-03-03", "expires_on": "2027-03-03"}
# Un dia que no existe, con hora, sin el formato, vacio y fuera de 1900 a 2100.
WRONG_DAYS = (
    "2027-02-30",
    "2027-03-03T00:00:00",
    "2027-03-03 10:00",
    "3/3/2027",
    "",
    "1899-12-31",
    "2101-01-01",
)


def _dates(document: object) -> tuple[object, object]:
    assert isinstance(document, dict)
    return document["issued_on"], document["expires_on"]


def test_a_document_is_uploaded_and_corrected_with_its_dates(
    owner: TestClient, category: str
) -> None:
    """AC-019."""
    itv = uploaded(owner, category, "itv", **ITV)

    later = owner.patch(url(itv), json={"expires_on": "2028-03-03"})
    emptied = owner.patch(url(itv), json={"expires_on": None})

    assert _dates(itv) == ("2026-03-03", "2027-03-03")
    assert later.status_code == 200, later.text
    assert _dates(later.json()) == ("2026-03-03", "2028-03-03")
    assert _dates(emptied.json()) == ("2026-03-03", None)
    assert _dates(owner.get(url(itv)).json()) == ("2026-03-03", None)


def test_a_document_uploaded_without_dates_has_none(owner: TestClient, category: str) -> None:
    """AC-019."""
    assert _dates(uploaded(owner, category)) == (None, None)


@pytest.mark.parametrize("field", ["issued_on", "expires_on"])
@pytest.mark.parametrize("day", WRONG_DAYS)
def test_a_wrong_date_is_refused_on_upload(
    owner: TestClient, category: str, saved: Saved, settings: Settings, field: str, day: str
) -> None:
    """AC-220: sin guardar nada, tampoco el fichero."""
    before = saved()

    refused = upload(owner, category, a_pdf(), **{field: day})

    assert_refused(refused, 422, fields=[f"body.{field}"])
    assert saved() == before
    assert on_disk(settings) == []


@pytest.mark.parametrize("day", [*WRONG_DAYS, 20270303])
def test_a_wrong_date_is_refused_on_correction(
    owner: TestClient, category: str, saved: Saved, day: object
) -> None:
    """AC-220."""
    itv = uploaded(owner, category, "itv", **ITV)
    before = saved()

    refused = owner.patch(url(itv), json={"issued_on": day})

    assert_refused(refused, 422, fields=["body.issued_on"])
    assert saved() == before


def test_expiring_before_its_date_is_refused_on_upload(
    owner: TestClient, category: str, saved: Saved, settings: Settings
) -> None:
    """AC-220."""
    before = saved()

    refused = upload(owner, category, a_pdf(), issued_on="2027-03-03", expires_on="2026-03-03")

    assert_refused(refused, 422, fields=["body.expires_on"])
    assert saved() == before
    assert on_disk(settings) == []


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"issued_on": "2028-01-01"}, "body.issued_on"),
        ({"expires_on": "2025-01-01"}, "body.expires_on"),
        ({"issued_on": "2028-01-01", "expires_on": "2027-12-31"}, "body.expires_on"),
    ],
)
def test_expiring_before_its_date_is_refused_on_correction(
    owner: TestClient, category: str, saved: Saved, change: dict[str, str], field: str
) -> None:
    """AC-220: si llega solo una fecha, se compara con la otra que ya tenia."""
    itv = uploaded(owner, category, "itv", **ITV)
    before = saved()

    refused = owner.patch(url(itv), json=change)

    assert_refused(refused, 422, fields=[field])
    assert saved() == before


def test_the_database_refuses_expiring_before_its_date(
    app_container: Container, owner: TestClient, category: str
) -> None:
    """El invariante de la spec, tambien si se escribe por otra via."""
    itv = uploaded(owner, category, "itv", **ITV)
    change = text("UPDATE document SET expires_on = '2025-01-01' WHERE id = :id")

    with (
        pytest.raises(IntegrityError, match="ck_document_dates"),
        unit_of_work(app_container.session_factory) as session,
    ):
        session.execute(change, {"id": itv["id"]})


# --- Al actualizar

_THEN = "2026-12-29 10:00:00.000000"


def _before_the_dates(settings: Settings) -> Config:
    """Un documento de cada taller, escrito con SQL: el codigo ya es el nuevo."""
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    config.set_main_option("sqlalchemy.url", settings.database_url)
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    command.upgrade(config, "0012")
    with closing(sqlite3.connect(settings.database_path)) as db:
        [category] = db.execute("SELECT id FROM category LIMIT 1").fetchone()
        for number, workshop in enumerate(("norte", "sur")):
            db.execute("INSERT INTO workshop VALUES (?, ?, 1, ?)", (workshop, workshop, _THEN))
            db.execute(
                "INSERT INTO stored_file VALUES (?, ?, ?, 'pdf', 'application/pdf', 10)",
                (workshop, f"{number:064}", f"{workshop}.pdf"),
            )
            db.execute(
                "INSERT INTO document (id, workshop_id, file_id, original_name, title, kind, "
                "category_id, description, is_shared, is_trashed, is_general, created_at) "
                "VALUES (?, ?, ?, ?, ?, 'invoice', ?, 'Cambio de aceite', ?, 0, 1, ?)",
                (
                    workshop,
                    workshop,
                    workshop,
                    f"{workshop}.pdf",
                    "Factura",
                    category,
                    workshop == "sur",
                    _THEN,
                ),
            )
        db.commit()
    return config


def _documents(settings: Settings) -> dict[str, dict[str, object]]:
    with closing(sqlite3.connect(settings.database_path)) as db:
        db.row_factory = sqlite3.Row
        return {row["id"]: dict(row) for row in db.execute("SELECT * FROM document")}


def _triggers(settings: Settings) -> set[str]:
    with closing(sqlite3.connect(settings.database_path)) as db:
        found = db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'")
        return {name for (name,) in found}


def test_the_documents_already_there_get_no_dates(settings: Settings) -> None:
    """AC-127: y la tabla no se reconstruye, que perderia los disparadores del indice."""
    config = _before_the_dates(settings)
    before, triggers = _documents(settings), _triggers(settings)

    command.upgrade(config, "head")

    after = _documents(settings)
    dates = {key: (row.pop("issued_on"), row.pop("expires_on")) for key, row in after.items()}
    assert dates == {"norte": (None, None), "sur": (None, None)}
    assert after == before
    assert _triggers(settings) == triggers
    assert {"document_added", "document_changed", "document_deleted"} <= triggers
