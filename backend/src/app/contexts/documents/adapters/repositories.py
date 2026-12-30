"""Repositorio de documentos sobre SQLite.

Toda consulta lleva el filtro de lo que ve el taller: lo suyo y lo compartido (WKS-R006).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Collection, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import asdict, dataclass, replace
from datetime import date

import sqlalchemy as sa
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session as DbSession

from app.contexts.documents.adapters.annotation_repository import SqlAnnotationRepository
from app.contexts.documents.adapters.expiring import covered, expiring
from app.contexts.documents.adapters.preparation_repository import SqlPreparationRepository
from app.contexts.documents.adapters.search_repository import SqlDocumentSearch
from app.contexts.documents.adapters.tables import (
    DocumentBrandRow,
    DocumentModelRow,
    DocumentRow,
    DocumentSettingsRow,
    DocumentVehicleRow,
    StoredFileRow,
)
from app.contexts.documents.adapters.visibility import conditions, is_visible_to
from app.contexts.documents.domain.document import (
    AlreadySharedError,
    Brand,
    ChosenCategoryNotFoundError,
    ChosenModelNotFoundError,
    ChosenVehicleNotFoundError,
    Document,
    DocumentKind,
    DocumentNotFoundError,
    DocumentTakenError,
    FileFormat,
    StoredFile,
    VehicleToLinkNotFoundError,
)
from app.contexts.documents.domain.settings import DocumentSettings
from app.contexts.documents.ports.preparation import PreparationQueue, PreparationRepository
from app.contexts.documents.ports.repositories import (
    ActiveCars,
    AnnotationRepository,
    AuthorNames,
    CategoryBranch,
    DocumentRepository,
    DocumentsTransaction,
    SettingsRepository,
    VehicleBrands,
)
from app.contexts.documents.ports.search import (
    CategoryNames,
    DocumentFilters,
    DocumentSearch,
    VehicleNames,
)
from app.platform.audit import SqlAuditLog
from app.platform.db import fetch_page, rejection_as, store_transaction
from app.shared.audit import AuditLog
from app.shared.events import EventPublisher
from app.shared.pagination import Page, PagedResult

_FOREIGN_KEY = "FOREIGN KEY constraint failed"
_ONLY_SETTINGS = 1


def _workshop_has_no_other() -> AbstractContextManager[None]:
    reason = "UNIQUE constraint failed: document.workshop_id, document.file_id"
    return rejection_as(DocumentTakenError(), reason)


def _nobody_shares_it() -> AbstractContextManager[None]:
    return rejection_as(AlreadySharedError(), "UNIQUE constraint failed: document.file_id")


def _category_exists() -> AbstractContextManager[None]:
    """No puede ser el taller, que sale de la sesion, ni el fichero, que se acaba de guardar."""
    return rejection_as(ChosenCategoryNotFoundError(), _FOREIGN_KEY)


def _is(workshop_id: str, document_id: str) -> sa.ColumnElement[bool]:
    return sa.and_(DocumentRow.workshop_id == workshop_id, DocumentRow.id == document_id)


def _to_file(row: StoredFileRow) -> StoredFile:
    return StoredFile(
        id=row.id,
        content_hash=row.content_hash,
        relative_path=row.relative_path,
        format=FileFormat(row.format),
        media_type=row.media_type,
        size_bytes=row.size_bytes,
    )


@dataclass(frozen=True)
class _Links:
    brands: Sequence[Brand] = ()
    model_ids: Sequence[str] = ()
    vehicle_ids: Sequence[str] = ()


def _to_document(row: DocumentRow, file: StoredFile, links: _Links) -> Document:
    return Document(
        id=row.id,
        workshop_id=row.workshop_id,
        file=file,
        original_name=row.original_name,
        title=row.title,
        kind=DocumentKind(row.kind),
        category_id=row.category_id,
        description=row.description,
        issued_on=row.issued_on,
        expires_on=row.expires_on,
        is_general=row.is_general,
        brands=links.brands,
        model_ids=links.model_ids,
        vehicle_ids=links.vehicle_ids,
        is_shared=row.is_shared,
        is_trashed=row.is_trashed,
        created_at=row.created_at,
    )


def _to_values(document: Document) -> dict[str, object]:
    return {
        "id": document.id,
        "workshop_id": document.workshop_id,
        "file_id": document.file.id,
        "original_name": document.original_name,
        "title": document.title,
        "kind": document.kind,
        "category_id": document.category_id,
        "description": document.description,
        "issued_on": document.issued_on,
        "expires_on": document.expires_on,
        "is_general": document.is_general,
        "is_shared": document.is_shared,
        "is_trashed": document.is_trashed,
        "created_at": document.created_at,
    }


class SqlDocumentRepository:
    def __init__(self, db: DbSession) -> None:
        self._db = db

    def list_page(
        self, workshop_id: str, filters: DocumentFilters, page: Page
    ) -> PagedResult[Document]:
        query = sa.select(DocumentRow).where(*conditions(workshop_id, filters))
        # Dos documentos se pueden subir a la vez: sin el identificador habria empates.
        order = (DocumentRow.created_at.desc(), DocumentRow.id)
        found = fetch_page(self._db, query.order_by(*order), page, lambda row: row)
        return PagedResult(self._to_documents(workshop_id, found.items), found.total)

    def get(self, workshop_id: str, document_id: str) -> Document | None:
        query = sa.select(DocumentRow).where(DocumentRow.id == document_id)
        return self._find(workshop_id, query)

    def get_many(self, workshop_id: str, ids: Collection[str]) -> Mapping[str, Document]:
        query = sa.select(DocumentRow).where(DocumentRow.id.in_(ids), is_visible_to(workshop_id))
        found = self._to_documents(workshop_id, self._db.scalars(query).all())
        return {document.id: document for document in found}

    def count_by_category(self, workshop_id: str, filters: DocumentFilters) -> Mapping[str, int]:
        row = DocumentRow
        counts = sa.select(row.category_id, sa.func.count()).group_by(row.category_id)
        return dict(self._db.execute(counts.where(*conditions(workshop_id, filters))).all())

    def find_same_file(self, workshop_id: str, content_hash: str) -> Document | None:
        query = sa.select(DocumentRow).join(StoredFileRow, StoredFileRow.id == DocumentRow.file_id)
        same = query.where(StoredFileRow.content_hash == content_hash)
        own_first = sa.case((DocumentRow.workshop_id == workshop_id, 0), else_=1)
        return self._find(workshop_id, same.order_by(own_first))

    def find_shared(self, file_id: str) -> str | None:
        shared = sa.and_(DocumentRow.file_id == file_id, DocumentRow.is_shared)
        return self._db.scalar(sa.select(DocumentRow.id).where(shared))

    def add(self, document: Document) -> Document:
        kept = replace(document, file=self._keep_file(document.file))
        with _workshop_has_no_other(), _nobody_shares_it(), _category_exists():
            self._db.execute(sa.insert(DocumentRow).values(**_to_values(kept)))
        self._save_brands(kept)
        self._save_models(kept)
        with rejection_as(ChosenVehicleNotFoundError(), _FOREIGN_KEY):
            for vehicle_id in kept.vehicle_ids:
                self._link(kept.workshop_id, kept.id, vehicle_id)
        return kept

    def update(self, document: Document) -> None:
        query = sa.update(DocumentRow).where(_is(document.workshop_id, document.id))
        with _nobody_shares_it(), _category_exists():
            changed = self._db.scalar(
                query.values(**_to_values(document)).returning(DocumentRow.id)
            )
        if changed is None:
            raise DocumentNotFoundError
        for link in (DocumentBrandRow, DocumentModelRow):
            self._db.execute(sa.delete(link).where(link.document_id == document.id))
        self._save_brands(document)
        self._save_models(document)

    def delete(self, workshop_id: str, document_id: str) -> StoredFile | None:
        """Sus vinculos y anotaciones se van con el: lo hace la base de datos."""
        query = sa.delete(DocumentRow).where(_is(workshop_id, document_id))
        file_id = self._db.scalar(query.returning(DocumentRow.file_id))
        if file_id is None:
            raise DocumentNotFoundError
        if self._db.scalar(
            sa.select(DocumentRow.id).where(DocumentRow.file_id == file_id).limit(1)
        ):
            return None
        unused = self._db.scalars(sa.select(StoredFileRow).where(StoredFileRow.id == file_id)).one()
        file = _to_file(unused)
        self._db.execute(sa.delete(StoredFileRow).where(StoredFileRow.id == file_id))
        return file

    def link_vehicle(self, workshop_id: str, document_id: str, vehicle_id: str) -> None:
        with rejection_as(VehicleToLinkNotFoundError(), _FOREIGN_KEY):
            self._link(workshop_id, document_id, vehicle_id)

    def unlink_vehicle(self, workshop_id: str, document_id: str, vehicle_id: str) -> None:
        link = DocumentVehicleRow
        self._db.execute(
            sa.delete(link).where(
                link.workshop_id == workshop_id,
                link.document_id == document_id,
                link.vehicle_id == vehicle_id,
            )
        )

    def list_expiring(
        self,
        workshop_id: str,
        until: date,
        active_cars: Collection[str],
        page: Page,
        vehicle_id: str | None = None,
    ) -> PagedResult[Document]:
        query = expiring(workshop_id, until, active_cars, vehicle_id)
        found = fetch_page(self._db, query, page, lambda row: row)
        return PagedResult(self._to_documents(workshop_id, found.items), found.total)

    def is_covered(
        self, workshop_id: str, document: Document, active_cars: Collection[str]
    ) -> bool:
        return bool(self._db.scalar(covered(workshop_id, document.id, active_cars)))

    def _link(self, workshop_id: str, document_id: str, vehicle_id: str) -> None:
        link = sqlite_insert(DocumentVehicleRow).on_conflict_do_nothing()
        values = {"workshop_id": workshop_id, "document_id": document_id, "vehicle_id": vehicle_id}
        self._db.execute(link.values(**values))

    def _save_brands(self, document: Document) -> None:
        links = [
            {"document_id": document.id, "brand_key": each.key, "brand": each.name}
            for each in document.brands
        ]
        if links:
            self._db.execute(sa.insert(DocumentBrandRow), links)

    def _save_models(self, document: Document) -> None:
        links = [{"document_id": document.id, "model_id": each} for each in document.model_ids]
        if links:
            with rejection_as(ChosenModelNotFoundError(), _FOREIGN_KEY):
                self._db.execute(sa.insert(DocumentModelRow), links)

    def _keep_file(self, file: StoredFile) -> StoredFile:
        """Un contenido se guarda una sola vez, sea de quien sea (DOC-R008)."""
        same = sa.select(StoredFileRow).where(StoredFileRow.content_hash == file.content_hash)
        kept = self._db.scalar(same)
        if kept is not None:
            return _to_file(kept)
        self._db.execute(sa.insert(StoredFileRow).values(**asdict(file)))
        return file

    def _find(self, workshop_id: str, query: sa.Select[DocumentRow]) -> Document | None:
        row = self._db.scalar(query.where(is_visible_to(workshop_id)).limit(1))
        return None if row is None else self._to_documents(workshop_id, [row])[0]

    def _to_documents(self, workshop_id: str, rows: Sequence[DocumentRow]) -> list[Document]:
        """Los ficheros y los vinculos se piden de una vez, no documento a documento."""
        ids = [row.id for row in rows]
        files = sa.select(StoredFileRow).where(StoredFileRow.id.in_([row.file_id for row in rows]))
        file_of = {each.id: _to_file(each) for each in self._db.scalars(files)}
        model, car = DocumentModelRow, DocumentVehicleRow
        models = self._links(
            sa.select(model.document_id, model.model_id).where(model.document_id.in_(ids))
        )
        # De un documento compartido no se dice a que coches lo vinculan los demas.
        cars = self._links(
            sa.select(car.document_id, car.vehicle_id).where(
                car.document_id.in_(ids), car.workshop_id == workshop_id
            )
        )
        brands = self._brands(ids)
        return [
            _to_document(
                row,
                file_of[row.file_id],
                _Links(brands.get(row.id, ()), models.get(row.id, ()), cars.get(row.id, ())),
            )
            for row in rows
        ]

    def _brands(self, ids: Collection[str]) -> Mapping[str, tuple[Brand, ...]]:
        link = DocumentBrandRow
        query = sa.select(link.document_id, link.brand, link.brand_key).where(
            link.document_id.in_(ids)
        )
        found: defaultdict[str, list[Brand]] = defaultdict(list)
        for document_id, name, key in self._db.execute(query):
            found[document_id].append(Brand(name, key))
        return {
            document_id: tuple(sorted(brands, key=lambda brand: brand.key))
            for document_id, brands in found.items()
        }

    def _links(self, query: sa.Select[str, str]) -> Mapping[str, tuple[str, ...]]:
        found: defaultdict[str, list[str]] = defaultdict(list)
        for document_id, linked_id in self._db.execute(query):
            found[document_id].append(linked_id)
        return {document_id: tuple(sorted(ids)) for document_id, ids in found.items()}


class SqlSettingsRepository:
    def __init__(self, db: DbSession) -> None:
        self._db = db

    def get(self) -> DocumentSettings | None:
        value = self._db.scalar(sa.select(DocumentSettingsRow.max_upload_mb))
        return None if value is None else DocumentSettings(value)

    def save(self, settings: DocumentSettings) -> None:
        values = asdict(settings)
        row = sqlite_insert(DocumentSettingsRow).values(id=_ONLY_SETTINGS, **values)
        self._db.execute(row.on_conflict_do_update(index_elements=["id"], set_=values))


@dataclass(frozen=True, kw_only=True)
class OtherContexts:
    """Lo que ponen otros contextos, en la misma transaccion. Los une `container.py`."""

    branch: CategoryBranch
    category_names: CategoryNames
    vehicle_names: VehicleNames
    brands: VehicleBrands
    cars: ActiveCars
    authors: AuthorNames
    queue: PreparationQueue
    events: EventPublisher


class SqlDocumentsStore:
    def __init__(self, db: DbSession, others: OtherContexts) -> None:
        self.documents: DocumentRepository = SqlDocumentRepository(db)
        self.preparations: PreparationRepository = SqlPreparationRepository(db, self.documents)
        self.annotations: AnnotationRepository = SqlAnnotationRepository(db)
        self.settings: SettingsRepository = SqlSettingsRepository(db)
        self.search: DocumentSearch = SqlDocumentSearch(db, self.documents)
        self.branch = others.branch
        self.category_names = others.category_names
        self.vehicle_names = others.vehicle_names
        self.brands = others.brands
        self.cars = others.cars
        self.authors = others.authors
        self.queue = others.queue
        self.audit: AuditLog = SqlAuditLog(db)
        self.events = others.events


def documents_transaction(
    open_session: Callable[[], AbstractContextManager[DbSession]],
    others_of: Callable[[DbSession], OtherContexts],
) -> DocumentsTransaction:
    """Aqui no se puede importar nada de otro contexto (ARCH-R002)."""
    return store_transaction(open_session, lambda db: SqlDocumentsStore(db, others_of(db)))
