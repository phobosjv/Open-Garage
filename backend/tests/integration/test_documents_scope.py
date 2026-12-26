"""Para qué coches sirve un documento: por la API y al actualizar (DOC-R002).

Todo es inventado (TEST-R006).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from contextlib import closing

import pytest
from alembic import command
from alembic.config import Config
from documents_support import Saved, a_pdf, assert_refused, on_disk, upload, uploaded, url
from fastapi.testclient import TestClient
from search_support import new_model

from app.config import Settings
from app.container import Container
from app.contexts.identity.domain.account import Account
from app.platform.migrations import ALEMBIC_DIR

SignIn = Callable[..., TestClient]
NOW = "2026-12-22 10:00:00.000000"


@pytest.fixture
def brands(app_container: Container, no_initial_models: None) -> None:
    """Citroën y Suzuki, con un modelo cada una."""
    new_model(app_container, brand="Citroën", name="C3")
    new_model(app_container, brand="Suzuki", name="Swift")


def _scope(document: object) -> tuple[object, ...]:
    body = document if isinstance(document, dict) else document.json()  # type: ignore[attr-defined]
    return body["is_general"], body["brands"], body["model_ids"], body["vehicle_ids"]


@pytest.mark.usefixtures("brands")
def test_document_for_a_brand(owner: TestClient, category: str) -> None:
    """AC-018: se escribe como se quiera y se guarda como sale en la lista."""
    document = uploaded(owner, category, brands=["citroen"])

    assert _scope(document) == (False, ["Citroën"], [], [])
    refused = owner.patch(url(document), json={"is_general": True})
    assert_refused(refused, 422, fields=["body.is_general"])
    general = owner.patch(url(document), json={"is_general": True, "brands": []})
    assert _scope(general) == (True, [], [], [])


@pytest.mark.usefixtures("brands")
def test_brands_come_once_and_in_alphabetical_order(owner: TestClient, category: str) -> None:
    document = uploaded(owner, category, brands=["SUZUKI", "citroën", "Suzuki"])

    assert document["brands"] == ["Citroën", "Suzuki"]
    changed = owner.patch(url(document), json={"brands": ["suzuki"]})
    assert changed.json()["brands"] == ["Suzuki"]


def test_correcting_can_leave_it_with_nothing(owner: TestClient, category: str) -> None:
    """AC-121."""
    document = uploaded(owner, category, is_general="true")

    changed = owner.patch(url(document), json={"is_general": False})

    assert changed.status_code == 200
    assert _scope(changed) == (False, [], [], [])


@pytest.mark.usefixtures("brands")
@pytest.mark.parametrize(
    "scope",
    [{"is_general": None}, {"is_general": "false"}, {"is_general": "true", "brands": ["suzuki"]}],
    ids=["nothing", "not_general", "general_and_brand"],
)
def test_upload_must_say_what_cars_it_is_for(
    owner: TestClient, category: str, settings: Settings, saved: Saved, scope: dict[str, object]
) -> None:
    """AC-219."""
    before = saved()

    refused = upload(owner, category, a_pdf(), **scope)

    assert_refused(refused, 422, fields=["body.is_general"])
    assert saved() == before
    assert on_disk(settings) == []


@pytest.mark.usefixtures("brands")
@pytest.mark.parametrize("names", [["Seat"], ["suzuki", "No existe"]], ids=["one", "among_others"])
def test_brand_without_models_does_not_exist(
    owner: TestClient, category: str, names: list[str]
) -> None:
    """AC-207: una marca solo está en la lista si tiene algún modelo."""
    refused = upload(owner, category, a_pdf(), brands=names)

    assert_refused(refused, 422, fields=["body.brands"])
    assert "No existe" not in refused.text
    document = uploaded(owner, category, brands=["suzuki"])
    assert_refused(owner.patch(url(document), json={"brands": names}), 422, fields=["body.brands"])


@pytest.mark.usefixtures("no_initial_models")
def test_more_than_twenty_brands_are_refused(
    app_container: Container, owner: TestClient, category: str
) -> None:
    """AC-207."""
    names = [f"Marca {each}" for each in range(21)]
    for name in names:
        new_model(app_container, brand=name, name="Uno")

    refused = upload(owner, category, a_pdf(), brands=names)

    assert_refused(refused, 422, fields=["body.brands"])
    assert len(uploaded(owner, category, brands=names[:20])["brands"]) == 20


@pytest.mark.usefixtures("brands")
def test_other_workshops_see_the_brands_and_only_the_admin_changes_them(
    owner: TestClient,
    signed_in: SignIn,
    add_account: Callable[..., Account],
    category: str,
    ana: Account,
) -> None:
    """DOC-R011: son datos del documento, como sus modelos. Sus coches, no (TEST-R010)."""
    document = uploaded(owner, category, brands=["suzuki"])
    assert owner.put(url(document, "/sharing")).status_code == 204
    add_account(ana.workshop_id, "rosa")
    rosa, admin = signed_in("rosa"), signed_in(ana.username)

    assert _scope(rosa.get(url(document))) == (False, ["Suzuki"], [], [])
    assert_refused(rosa.patch(url(document), json={"brands": ["citroen"]}), 403)
    assert admin.patch(url(document), json={"brands": ["citroen"]}).status_code == 200
    assert owner.get(url(document)).json()["brands"] == ["Citroën"]


# --- Al actualizar


def _before_this_change(settings: Settings) -> Config:
    """Cuatro documentos de Norte, escritos con SQL: el código ya es el nuevo."""
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    config.set_main_option("sqlalchemy.url", settings.database_url)
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    command.upgrade(config, "0011")
    with closing(sqlite3.connect(settings.database_path)) as db:
        [category] = db.execute("SELECT id FROM category LIMIT 1").fetchone()
        [model] = db.execute("SELECT id FROM vehicle_model LIMIT 1").fetchone()
        for workshop, car in (("norte", "rojo"), ("sur", "verde")):
            db.execute("INSERT INTO workshop VALUES (?, ?, 1, ?)", (workshop, workshop, NOW))
            db.execute(
                "INSERT INTO vehicle_unit (id, workshop_id, model_id, alias, is_archived, "
                "created_at) VALUES (?, ?, ?, ?, 0, ?)",
                (car, workshop, model, car, NOW),
            )
        for number, name in enumerate(("sin nada", "de un coche", "de un modelo", "compartido")):
            db.execute(
                "INSERT INTO stored_file VALUES (?, ?, ?, 'pdf', 'application/pdf', 10)",
                (name, f"{number:064}", f"{name}.pdf"),
            )
            db.execute(
                "INSERT INTO document (id, workshop_id, file_id, original_name, title, kind, "
                "category_id, is_shared, is_trashed, created_at) "
                "VALUES (?, 'norte', ?, ?, ?, 'manual', ?, ?, 0, ?)",
                (name, name, f"{name}.pdf", name, category, name == "compartido", NOW),
            )
        db.execute("INSERT INTO document_vehicle VALUES ('de un coche', 'rojo', 'norte')")
        db.execute("INSERT INTO document_model VALUES ('de un modelo', ?)", (model,))
        # Otro taller lo usa con un coche suyo, que Norte no ve.
        db.execute("INSERT INTO document_vehicle VALUES ('compartido', 'verde', 'sur')")
        db.commit()
    return config


def test_documents_without_links_stay_general_after_updating(settings: Settings) -> None:
    """AC-120: sin modelo ni coche de su taller eran generales, y lo siguen siendo."""
    config = _before_this_change(settings)

    command.upgrade(config, "head")

    with closing(sqlite3.connect(settings.database_path)) as db:
        general = dict(db.execute("SELECT id, is_general FROM document").fetchall())
    assert general == {"sin nada": 1, "de un coche": 0, "de un modelo": 0, "compartido": 1}
