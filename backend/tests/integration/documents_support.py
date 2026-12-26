"""Ayudas para probar `documents`. Todo es inventado (TEST-R006)."""

from __future__ import annotations

import hashlib
import io
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple
from zipfile import ZipFile

import sqlalchemy as sa
from fastapi.testclient import TestClient
from httpx import Response
from PIL import Image
from vehicles_support import a_model, a_unit, add

from app.config import Settings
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
Json = dict[str, object]

DOCUMENTS = "/api/v1/documents"
SETTINGS = "/api/v1/document-settings"
BOUNDARY = "frontera"
FORM = {"Content-Type": f"multipart/form-data; boundary={BOUNDARY}"}
CODES = {
    403: "permission_denied",
    404: "not_found",
    409: "conflict",
    411: "validation_error",
    413: "file_too_large",
    422: "validation_error",
    507: "storage_full",
}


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


# Lo que dice para que coches sirve, ademas de `is_general` (DOC-R002).
_LINKS = ("brands", "model_ids", "vehicle_ids")


def is_general_unless_said(data: Mapping[str, object]) -> bool:
    """Si no se dice para que coches sirve, es general: es lo que era antes de pedirlo."""
    return "is_general" not in data and not any(data.get(field) for field in _LINKS)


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
    if is_general_unless_said(data):
        values["is_general"] = True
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


# --- Por HTTP


def a_pdf(content: str = "frenos") -> bytes:
    return b"%PDF-1.4\n" + content.encode() + b"\n%%EOF"


def a_photo(image_format: str = "JPEG", **options: object) -> bytes:
    content = io.BytesIO()
    Image.effect_noise((48, 32), 80).convert("RGB").save(content, image_format, **options)
    return content.getvalue()


def an_office_file(main: str) -> bytes:
    """`main` es el tipo de su parte principal: es lo que distingue un Word de un Excel."""
    prefix = "application/vnd.openxmlformats-officedocument"
    part = f'<Override PartName="/p" ContentType="{prefix}.{main}.main+xml"/>'
    content = io.BytesIO()
    with ZipFile(content, "w") as archive:
        archive.writestr("[Content_Types].xml", f"<Types>{part}</Types>")
    return content.getvalue()


def form_part(name: str, value: bytes = b"x", filename: str | None = None) -> bytes:
    """Un trozo de un formulario, para montar a mano los que un navegador no enviaria."""
    file = "" if filename is None else f'; filename="{filename}"'
    head = f'--{BOUNDARY}\r\nContent-Disposition: form-data; name="{name}"{file}\r\n\r\n'
    return head.encode() + value + b"\r\n"


def upload(
    browser: TestClient,
    category_id: str,
    content: bytes,
    name: str = "frenos.pdf",
    /,
    **data: object,
) -> Response:
    """Un dato en `None` no se envia. Sin decir para que coches sirve, es general."""
    fields = {"title": "Frenos", "kind": "manual", "category_id": category_id, **data}
    if is_general_unless_said(data):
        fields["is_general"] = "true"
    sent = {field: value for field, value in fields.items() if value is not None}
    return browser.post(DOCUMENTS, data=sent, files={"file": (name, content)})


def uploaded(
    browser: TestClient, category_id: str, content: str = "frenos", **data: object
) -> Json:
    created = upload(browser, category_id, a_pdf(content), **data)
    assert created.status_code == 201, created.text
    document: Json = created.json()
    return document


def url(document: Json, rest: str = "") -> str:
    return f"{DOCUMENTS}/{document['id']}{rest}"


def listed(browser: TestClient, **filters: object) -> list[object]:
    """Los identificadores, en el orden en que llegan."""
    found = browser.get(DOCUMENTS, params=filters)  # type: ignore[arg-type]
    assert found.status_code == 200, found.text
    return [document["id"] for document in found.json()["items"]]


def on_disk(settings: Settings) -> list[Path]:
    return [path for path in settings.storage_root.rglob("*") if path.is_file()]


def assert_refused(response: Response, status: int, **details: object) -> None:
    error = response.json()["error"]
    expected = (status, CODES[status], details)
    assert (response.status_code, error["code"], error["details"]) == expected
