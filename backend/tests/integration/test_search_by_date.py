"""Lo de un coche, sin palabras, va por la fecha del documento (SEA-R011). Todo es inventado."""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from identity_support import NOW, FakeClock
from search_support import new_car, new_model, shelved, titles

from app.container import Container
from app.contexts.identity.domain.account import Account

TODAY = NOW.date()


@pytest.fixture
def car(no_initial_models: None, app_container: Container, paco: Account) -> str:
    """Antes, sin la lista de partida: cada prueba ve solo los modelos que crea."""
    return new_car(app_container, paco.workshop_id, new_model(app_container), "Rojo")


@pytest.fixture
def shelf(owner: TestClient, category: str, car: str, clock: FakeClock) -> None:
    """Cinco facturas, cada una subida en otro momento. Solo hacia atras: la sesion no caduca."""
    invoices = (
        ("Factura de hace dos años", timedelta(), TODAY - timedelta(days=730), [car]),
        ("Factura general de hace un año", timedelta(hours=2), TODAY - timedelta(days=365), []),
        ("Factura sin fecha", timedelta(days=1), None, [car]),
        ("Factura de hace un mes", timedelta(days=7), TODAY - timedelta(days=30), [car]),
        ("Factura general sin fecha", timedelta(days=30), None, []),
    )
    for title, ago, issued_on, vehicle_ids in invoices:
        clock.now = NOW - ago
        day = None if issued_on is None else issued_on.isoformat()
        shelved(owner, category, title, issued_on=day, vehicle_ids=vehicle_ids or None)
    clock.now = NOW


@pytest.mark.usefixtures("shelf")
def test_what_fits_a_car_goes_by_its_date(owner: TestClient, car: str) -> None:
    """AC-014: dentro de cada grupo, por su fecha o, sin ella, por cuando se subio."""
    assert titles(owner, vehicle_id=car) == [
        "Factura sin fecha",
        "Factura de hace un mes",
        "Factura de hace dos años",
        "Factura general sin fecha",
        "Factura general de hace un año",
    ]


@pytest.mark.usefixtures("shelf")
def test_with_words_the_order_does_not_change(owner: TestClient, car: str) -> None:
    """AC-014: con palabras, de lo subido mas reciente a lo mas antiguo en cada grupo."""
    assert titles(owner, "factura", vehicle_id=car) == [
        "Factura de hace dos años",
        "Factura sin fecha",
        "Factura de hace un mes",
        "Factura general de hace un año",
        "Factura general sin fecha",
    ]


@pytest.mark.usefixtures("shelf")
def test_without_a_car_the_order_does_not_change(owner: TestClient, category: str) -> None:
    """AC-014: solo con un filtro, de lo subido mas reciente a lo mas antiguo."""
    assert titles(owner, category_id=category) == [
        "Factura de hace dos años",
        "Factura general de hace un año",
        "Factura sin fecha",
        "Factura de hace un mes",
        "Factura general sin fecha",
    ]
