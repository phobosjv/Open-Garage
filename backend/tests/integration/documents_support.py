"""Ayudas para probar `documents`. Todo es inventado (TEST-R006)."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime
from typing import NamedTuple

import sqlalchemy as sa
from vehicles_support import a_model, a_unit, add

from app.container import Container
from app.contexts.documents.domain.document import Document, DocumentKind, FileFormat, StoredFile
from app.contexts.documents.ports.repositories import DocumentFilters, DocumentsTransaction
from app.contexts.identity.domain.account import Account
from app.contexts.identity.domain.workshop import Workshop
from app.contexts.vehicles.domain.vehicle_model import VehicleModel
from app.shared.ids import new_id
from app.shared.pagination import Page

NOW = datetime(2026, 12, 23, 10, 0, tzinfo=UTC)
ALL = DocumentFilters()
TRASH = DocumentFilters(is_trashed=True)

Saved = Callable[[], dict[str, list[sa.Row]]]


class Garage(NamedTuple):
    """Un taller con una cuenta y dos coches del mismo modelo."""

    id: str
    account_id: str
    red: str
    blue: str


def open_garage(container: Container, name: str, model: VehicleModel) -> Garage:
    workshop = Workshop.create(f"Taller {name}", NOW)
    account = Account.first_owner(workshop.id, f"cuenta.{name.lower()}", "hash", NOW)
    with container.identity_transaction() as identity:
        identity.workshops.add(workshop)
        identity.accounts.add(account)
    red, blue = (a_unit(workshop.id, model, alias=alias) for alias in ("Rojo", "Azul"))
    add(container.vehicles_transaction, red, blue)
    return Garage(workshop.id, account.id, red.id, blue.id)


def add_model(container: Container, name: str) -> VehicleModel:
    model = a_model(name=name)
    add(container.vehicles_transaction, model)
    return model


def a_file(content: str) -> StoredFile:
    """Dos con el mismo contenido son dos ficheros distintos, como al subirlos."""
    file_id, content_hash = new_id(), hashlib.sha256(content.encode()).hexdigest()
    return StoredFile(
        id=file_id,
        content_hash=content_hash,
        relative_path=f"{content_hash[:2]}/{content_hash}-{file_id}.pdf",
        format=FileFormat.PDF,
        media_type="application/pdf",
        size_bytes=len(content),
    )


def a_document(
    garage: Garage, category_id: str, content: str = "frenos", **data: object
) -> Document:
    values: dict[str, object] = {
        "original_name": f"{content}.pdf",
        "title": f"Manual de {content}",
        "kind": DocumentKind.MANUAL,
        "category_id": category_id,
        **data,
    }
    return Document.create(garage.id, a_file(content), NOW, **values)  # type: ignore[arg-type]


def save(documents: DocumentsTransaction, *items: Document) -> None:
    with documents() as store:
        for item in items:
            store.documents.add(item)


def titles(
    documents: DocumentsTransaction, garage: Garage, filters: DocumentFilters = ALL
) -> list[str]:
    with documents() as store:
        found = store.documents.list_page(garage.id, filters, Page())
    assert found.total == len(found.items)
    return [document.title for document in found.items]
