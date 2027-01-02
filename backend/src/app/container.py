"""Composicion e inyeccion de dependencias (ARCH-R005).

Unico lugar donde se decide que implementacion concreta satisface cada puerto.
Sin service locator ni singletons ocultos: las dependencias se construyen aqui
y se pasan explicitamente a los casos de uso.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from functools import cached_property, partial

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.container_identity import IdentityProviders
from app.container_obd import ObdProviders
from app.container_ops import OpsProviders
from app.contexts.customers.adapters.repositories import customers_transaction
from app.contexts.customers.application.customers import Customers
from app.contexts.customers.ports.repositories import CustomersTransaction
from app.contexts.documents.adapters.derived_files import LocalDerivedFiles
from app.contexts.documents.adapters.files import LocalDocumentFiles
from app.contexts.documents.adapters.ocr_photos import PillowPhotoReader
from app.contexts.documents.adapters.office import LibreOfficeConverter
from app.contexts.documents.adapters.other_contexts import (
    SqlCategoryDocuments,
    SqlVehicleDocuments,
)
from app.contexts.documents.adapters.poppler import PopplerPdfReader
from app.contexts.documents.adapters.repositories import OtherContexts, documents_transaction
from app.contexts.documents.application.annotations import Annotations
from app.contexts.documents.application.documents import Documents
from app.contexts.documents.application.preparations import Preparations
from app.contexts.documents.application.searches import Searches
from app.contexts.documents.application.text_extraction import (
    FileReaders,
    ScannedPages,
    TextExtraction,
)
from app.contexts.documents.application.uploads import Uploads
from app.contexts.documents.domain.events import DocumentIngested, ScannedPagesFound
from app.contexts.documents.domain.settings import DocumentSettings
from app.contexts.documents.ports.files import DocumentFiles
from app.contexts.documents.ports.preparation import DerivedFiles
from app.contexts.documents.ports.repositories import DocumentsTransaction
from app.contexts.identity.adapters.repositories import SqlAuthorNames, identity_transaction
from app.contexts.identity.adapters.security import Argon2PasswordHasher, hmac_fingerprint
from app.contexts.identity.application.access import Access
from app.contexts.identity.application.admin_accounts import AdminAccounts
from app.contexts.identity.application.management import Accounts, Workshops
from app.contexts.identity.ports.repositories import IdentityTransaction
from app.contexts.identity.ports.security import Fingerprint, PasswordHasher
from app.contexts.jobs.adapters.other_contexts import SqlPreparationQueue
from app.contexts.jobs.adapters.repositories import SqlJobRepository, jobs_transaction
from app.contexts.jobs.application.new_documents import (
    enqueue_new_document,
    enqueue_scanned_pages,
)
from app.contexts.jobs.application.queue import Queue
from app.contexts.jobs.domain.job import JobKind
from app.contexts.jobs.ports.handlers import JobHandler, JobHandlers
from app.contexts.jobs.ports.repositories import JobsTransaction
from app.contexts.taxonomy.adapters.repositories import (
    SqlCategoryBranch,
    SqlCategoryNames,
    taxonomy_transaction,
)
from app.contexts.taxonomy.application.categories import Categories
from app.contexts.taxonomy.ports.repositories import TaxonomyTransaction
from app.contexts.vehicles.adapters.other_contexts import (
    SqlActiveCars,
    SqlVehicleBrands,
    SqlVehicleNames,
)
from app.contexts.vehicles.adapters.photos import LocalVehiclePhotos
from app.contexts.vehicles.adapters.repositories import SqlCustomerVehicles, vehicles_transaction
from app.contexts.vehicles.application.models import Models
from app.contexts.vehicles.application.photos import Photos
from app.contexts.vehicles.application.units import Units
from app.contexts.vehicles.ports.photos import VehiclePhotos
from app.contexts.vehicles.ports.repositories import VehiclesTransaction
from app.platform.db import create_db_engine, create_session_factory, unit_of_work
from app.platform.filestore import FileStore
from app.platform.ocr import OcrPort
from app.platform.tesseract import TesseractOcr
from app.shared.clock import Clock, utc_now
from app.shared.events import EventBus, EventPublisher
from app.worker.handlers.documents import DocumentHandler, Step


def _document_events(session: Session) -> EventPublisher:
    """Quien atiende a `documents`, dentro de la misma transaccion (ARCH-R010)."""
    bus = EventBus()
    jobs = SqlJobRepository(session)
    bus.subscribe(
        DocumentIngested,
        lambda event: enqueue_new_document(jobs, event.document_id, event.occurred_at),
    )
    bus.subscribe(
        ScannedPagesFound,
        lambda event: enqueue_scanned_pages(jobs, event.document_id, event.occurred_at),
    )
    return bus


class Container(OpsProviders, IdentityProviders, ObdProviders):
    """Contenedor de dependencias. Cada contexto anade aqui sus proveedores.

    Las pruebas pasan un reloj simulado y un Argon2id barato. Todo lo demas es lo real.
    """

    def __init__(
        self,
        settings: Settings,
        clock: Clock = utc_now,
        password_hasher: PasswordHasher | None = None,
    ) -> None:
        self.settings = settings
        self.clock = clock
        self.password_hasher = password_hasher or Argon2PasswordHasher()

    @cached_property
    def engine(self) -> Engine:
        return create_db_engine(self.settings.database_url, self.settings.database_path.parent)

    @cached_property
    def session_factory(self) -> sessionmaker[Session]:
        return create_session_factory(self.engine)

    @cached_property
    def file_store(self) -> FileStore:
        return FileStore(self.settings.storage_root)

    @cached_property
    def identity_transaction(self) -> IdentityTransaction:
        return identity_transaction(partial(unit_of_work, self.session_factory))

    @cached_property
    def identity_reading(self) -> IdentityTransaction:
        return identity_transaction(self.session_factory)

    @cached_property
    def fingerprint(self) -> Fingerprint:
        return hmac_fingerprint(self.settings.secret_key.get_secret_value())

    @cached_property
    def access(self) -> Access:
        return Access(
            write=self.identity_transaction,
            read=self.identity_reading,
            hasher=self.password_hasher,
            fingerprint=self.fingerprint,
            clock=self.clock,
        )

    @cached_property
    def accounts(self) -> Accounts:
        return Accounts(
            write=self.identity_transaction,
            read=self.identity_reading,
            hasher=self.password_hasher,
            fingerprint=self.fingerprint,
            clock=self.clock,
        )

    @cached_property
    def workshops(self) -> Workshops:
        return Workshops(
            write=self.identity_transaction,
            read=self.identity_reading,
            hasher=self.password_hasher,
            clock=self.clock,
        )

    @cached_property
    def admin_accounts(self) -> AdminAccounts:
        return AdminAccounts(
            write=self.identity_transaction,
            hasher=self.password_hasher,
            fingerprint=self.fingerprint,
            clock=self.clock,
        )

    @cached_property
    def taxonomy_transaction(self) -> TaxonomyTransaction:
        return taxonomy_transaction(
            partial(unit_of_work, self.session_factory), documents_of=SqlCategoryDocuments
        )

    @cached_property
    def taxonomy_reading(self) -> TaxonomyTransaction:
        return taxonomy_transaction(self.session_factory, documents_of=SqlCategoryDocuments)

    @cached_property
    def categories(self) -> Categories:
        return Categories(
            write=self.taxonomy_transaction, read=self.taxonomy_reading, clock=self.clock
        )

    @cached_property
    def vehicles_transaction(self) -> VehiclesTransaction:
        return vehicles_transaction(
            partial(unit_of_work, self.session_factory), documents_of=SqlVehicleDocuments
        )

    @cached_property
    def vehicles_reading(self) -> VehiclesTransaction:
        return vehicles_transaction(self.session_factory, documents_of=SqlVehicleDocuments)

    @cached_property
    def vehicle_models(self) -> Models:
        return Models(write=self.vehicles_transaction, read=self.vehicles_reading, clock=self.clock)

    @cached_property
    def vehicle_units(self) -> Units:
        return Units(
            write=self.vehicles_transaction,
            read=self.vehicles_reading,
            photos=self.vehicle_photo_files,
            clock=self.clock,
        )

    @cached_property
    def vehicle_photos(self) -> Photos:
        return Photos(
            write=self.vehicles_transaction,
            read=self.vehicles_reading,
            files=self.vehicle_photo_files,
        )

    @cached_property
    def vehicle_photo_files(self) -> VehiclePhotos:
        return LocalVehiclePhotos(self.file_store)

    @cached_property
    def customers_transaction(self) -> CustomersTransaction:
        return customers_transaction(
            partial(unit_of_work, self.session_factory), vehicles_of=SqlCustomerVehicles
        )

    @cached_property
    def customers_reading(self) -> CustomersTransaction:
        return customers_transaction(self.session_factory, vehicles_of=SqlCustomerVehicles)

    @cached_property
    def customers(self) -> Customers:
        return Customers(
            write=self.customers_transaction, read=self.customers_reading, clock=self.clock
        )

    @cached_property
    def documents_transaction(self) -> DocumentsTransaction:
        return self._documents_with(partial(unit_of_work, self.session_factory))

    @cached_property
    def documents_reading(self) -> DocumentsTransaction:
        return self._documents_with(self.session_factory)

    def _documents_with(
        self, open_session: Callable[[], AbstractContextManager[Session]]
    ) -> DocumentsTransaction:
        # Sin OCR, lo escaneado espera en la cola, pero el documento ya esta listo (ARCH-R008).
        kinds = {JobKind.PREPARE_DOCUMENT}
        if self.settings.ocr_enabled:
            kinds.add(JobKind.READ_SCANNED_PAGES)
        return documents_transaction(
            open_session,
            others_of=lambda session: OtherContexts(
                branch=SqlCategoryBranch(session),
                category_names=SqlCategoryNames(session),
                vehicle_names=SqlVehicleNames(session),
                brands=SqlVehicleBrands(session),
                cars=SqlActiveCars(session),
                authors=SqlAuthorNames(session),
                queue=SqlPreparationQueue(session, kinds=kinds),
                events=_document_events(session),
            ),
        )

    @cached_property
    def document_files(self) -> DocumentFiles:
        return LocalDocumentFiles(self.file_store)

    @cached_property
    def derived_files(self) -> DerivedFiles:
        return LocalDerivedFiles(self.file_store)

    @cached_property
    def documents(self) -> Documents:
        return Documents(
            write=self.documents_transaction,
            read=self.documents_reading,
            files=self.document_files,
            derived=self.derived_files,
            clock=self.clock,
            zone=self.settings.zone,
        )

    @cached_property
    def preparations(self) -> Preparations:
        return Preparations(
            write=self.documents_transaction,
            read=self.documents_reading,
            derived=self.derived_files,
            clock=self.clock,
        )

    @cached_property
    def searches(self) -> Searches:
        return Searches(
            write=self.documents_transaction, read=self.documents_reading, clock=self.clock
        )

    @cached_property
    def annotations(self) -> Annotations:
        return Annotations(
            write=self.documents_transaction, read=self.documents_reading, clock=self.clock
        )

    @cached_property
    def uploads(self) -> Uploads:
        return Uploads(
            write=self.documents_transaction,
            read=self.documents_reading,
            files=self.document_files,
            clock=self.clock,
            default_settings=DocumentSettings(self.settings.max_upload_mb),
        )

    @cached_property
    def jobs_transaction(self) -> JobsTransaction:
        return jobs_transaction(partial(unit_of_work, self.session_factory))

    @cached_property
    def jobs_reading(self) -> JobsTransaction:
        return jobs_transaction(self.session_factory)

    @cached_property
    def queue(self) -> Queue:
        return Queue(write=self.jobs_transaction, read=self.jobs_reading, clock=self.clock)

    @cached_property
    def file_readers(self) -> FileReaders:
        return FileReaders(
            files=self.document_files,
            derived=self.derived_files,
            pdf=PopplerPdfReader(),
            photos=PillowPhotoReader(),
            office=LibreOfficeConverter(),
        )

    @cached_property
    def ocr(self) -> OcrPort:
        return TesseractOcr(self.settings.ocr_langs)

    @cached_property
    def text_extraction(self) -> TextExtraction:
        return TextExtraction(
            write=self.documents_transaction,
            read=self.documents_reading,
            readers=self.file_readers,
            clock=self.clock,
        )

    @cached_property
    def scanned_pages(self) -> ScannedPages:
        return ScannedPages(
            write=self.documents_transaction,
            read=self.documents_reading,
            readers=self.file_readers,
            ocr=self.ocr,
            clock=self.clock,
        )

    @cached_property
    def job_handlers(self) -> JobHandlers:
        """Quien hace cada trabajo. Sin OCR, lo escaneado espera en la cola (ARCH-R008)."""
        handlers = {JobKind.PREPARE_DOCUMENT: self._handler(self.text_extraction.run)}
        if self.settings.ocr_enabled:
            handlers[JobKind.READ_SCANNED_PAGES] = self._handler(self.scanned_pages.run)
        return handlers

    def _handler(self, step: Step) -> JobHandler:
        return DocumentHandler(step, exists=self._document_exists)

    def _document_exists(self, document_id: str) -> bool:
        with self.documents_reading() as store:
            return store.preparations.find(document_id) is not None
