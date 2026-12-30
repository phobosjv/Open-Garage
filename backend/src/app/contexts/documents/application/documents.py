"""Los documentos que ve un taller: los suyos y los compartidos (WKS-R006).

El taller sale siempre de la sesion (WKS-R002). Subirlos esta en `uploads.py`.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterator, Mapping
from dataclasses import replace
from datetime import date, tzinfo
from pathlib import Path
from typing import NamedTuple

from app.contexts.documents.domain.dates import (
    ExpiryNotice,
    last_noticed_day,
    listed_notice,
    notice_for,
)
from app.contexts.documents.domain.document import (
    AlreadySharedError,
    Brand,
    ChosenBrandNotFoundError,
    Document,
    DocumentChanges,
    DocumentNotFoundError,
)
from app.contexts.documents.ports.files import DocumentFiles
from app.contexts.documents.ports.preparation import DerivedFiles
from app.contexts.documents.ports.repositories import DocumentsStore, DocumentsTransaction
from app.contexts.documents.ports.search import DocumentFilters
from app.shared.audit import AuditEntry
from app.shared.clock import Clock
from app.shared.pagination import Page, PagedResult
from app.shared.principal import Principal, Role


class OpenedFile(NamedTuple):
    document: Document
    # El fichero tal cual o, en una foto de otro taller, su contenido sin la ubicacion.
    source: Path | bytes


class CategoryCount(NamedTuple):
    category_id: str
    # Con los de sus subcategorias.
    total: int


class NoticedCar(NamedTuple):
    id: str
    alias: str


class ExpiringDocument(NamedTuple):
    document: Document
    notice: ExpiryNotice
    # Sus coches activos, por alias.
    vehicles: tuple[NoticedCar, ...]


class Documents:
    def __init__(
        self,
        write: DocumentsTransaction,
        read: DocumentsTransaction,
        files: DocumentFiles,
        derived: DerivedFiles,
        clock: Clock,
        zone: tzinfo,
    ) -> None:
        self._write = write
        self._read = read
        self._files = files
        self._derived = derived
        self._clock = clock
        # La de TZ: de ella sale que dia es hoy (DOC-R018).
        self._zone = zone

    def list_page(
        self, actor: Principal, category_id: str | None, filters: DocumentFilters, page: Page
    ) -> PagedResult[Document]:
        """Con una categoria salen tambien los de sus subcategorias."""
        with self._read() as store:
            if category_id is not None:
                filters = replace(filters, category_ids=store.branch.ids(category_id))
            return store.documents.list_page(actor.workshop_id, filters, page)

    def count_by_category(
        self, actor: Principal, filters: DocumentFilters, page: Page
    ) -> PagedResult[CategoryCount]:
        """Cada numero es el total de `list_page` con esa categoria y los mismos filtros."""
        with self._read() as store:
            counts = store.documents.count_by_category(actor.workshop_id, filters)
            parents = store.branch.parents()
        totals: Counter[str] = Counter()
        for category_id, count in counts.items():
            for each in _with_those_above(category_id, parents):
                totals[each] += count
        found = [CategoryCount(*each) for each in sorted(totals.items())]
        return PagedResult(found[page.offset : page.offset + page.limit], len(found))

    def get(self, actor: Principal, document_id: str) -> Document:
        with self._read() as store:
            return visible_document(store, actor, document_id)

    def expiring(
        self, actor: Principal, page: Page, vehicle_id: str | None = None
    ) -> PagedResult[ExpiringDocument]:
        """Lo del taller que ha caducado o caduca pronto, sin tapar (DOC-R018, DOC-R019)."""
        today = self._today()
        with self._read() as store:
            cars = store.cars.aliases(actor.workshop_id)
            found = store.documents.list_expiring(
                actor.workshop_id, last_noticed_day(today), list(cars), page, vehicle_id
            )
        items = [
            ExpiringDocument(each, listed_notice(each.expires_on, today), _noticed(each, cars))
            for each in found.items
        ]
        return PagedResult(items, found.total)

    def expiry_notice(self, actor: Principal, document_id: str) -> ExpiryNotice | None:
        """Ninguno de otro taller, de la papelera ni tapado por otro (DOC-R019)."""
        today = self._today()
        with self._read() as store:
            document = visible_document(store, actor, document_id)
            notice = notice_for(document.expires_on, today)
            if notice is None or document.is_trashed:
                return None
            if not document.belongs_to(actor.workshop_id):
                return None
            cars = list(store.cars.aliases(actor.workshop_id))
            covered = store.documents.is_covered(actor.workshop_id, document, cars)
        return None if covered else notice

    def open_file(self, actor: Principal, document_id: str) -> OpenedFile:
        document = self.get(actor, document_id)
        file = document.file
        if file.format.is_photo and not document.belongs_to(actor.workshop_id):
            return OpenedFile(document, self._files.without_metadata(file))
        return OpenedFile(document, self._files.locate(file))

    def change(
        self,
        actor: Principal,
        document_id: str,
        changes: DocumentChanges,
        brand_names: Collection[str] | None = None,
    ) -> Document:
        """Tambien lo envia a la papelera y lo recupera (DOC-R012).

        `brand_names`: las marcas como las escribe quien corrige. None, si no cambian.
        """
        with self._write() as store:
            before = visible_document(store, actor, document_id)
            before.ensure_changeable_by(actor, changes)
            if brand_names is not None:
                changes = changes.copy()
                changes["brands"] = chosen_brands(store, brand_names)
            after = before.changed(changes)
            if after == before:
                return after
            store.documents.update(after)
            if not after.belongs_to(actor.workshop_id):
                store.audit.record(self._entry("document.corrected", after, actor))
        return after

    def share(self, actor: Principal, document_id: str) -> None:
        actor.require_role(Role.OWNER, Role.ADMIN)
        with self._write() as store:
            before = _of_own_workshop(store, actor, document_id)
            after = before.shared()
            if after == before:
                return
            existing_id = store.documents.find_shared(before.file.id)
            if existing_id is not None:
                raise AlreadySharedError(existing_id)
            store.documents.update(after)
            store.audit.record(self._entry("document.shared", after, actor))

    def unshare(self, actor: Principal, document_id: str) -> None:
        """Los demas dejan de verlo. Lo que hayan escrito sobre el se conserva (DOC-R010)."""
        actor.require_role(Role.OWNER, Role.ADMIN)
        with self._write() as store:
            before = _of_own_workshop(store, actor, document_id)
            after = before.unshared()
            if after == before:
                return
            store.documents.update(after)
            store.audit.record(self._entry("document.unshared", after, actor))

    def delete(self, actor: Principal, document_id: str) -> None:
        """Para siempre, y solo desde la papelera (DOC-R012).

        Los ficheros se borran al final, ya confirmado lo demas: si algo falla, siguen ahi.
        """
        actor.require_role(Role.OWNER, Role.ADMIN)
        with self._write() as store:
            document = _of_own_workshop(store, actor, document_id)
            document.ensure_deletable()
            unused_file = store.documents.delete(actor.workshop_id, document_id)
            store.audit.record(self._entry("document.deleted", document, actor))
        self._derived.delete(document_id)
        if unused_file is not None:
            self._files.delete(unused_file)

    def link_vehicle(self, actor: Principal, document_id: str, vehicle_id: str) -> None:
        with self._write() as store:
            visible_document(store, actor, document_id).ensure_accepts_vehicle(vehicle_id)
            store.documents.link_vehicle(actor.workshop_id, document_id, vehicle_id)

    def unlink_vehicle(self, actor: Principal, document_id: str, vehicle_id: str) -> None:
        """Se vincula antes para saber si el coche existe: son de otro contexto (ARCH-R002)."""
        with self._write() as store:
            visible_document(store, actor, document_id)
            store.documents.link_vehicle(actor.workshop_id, document_id, vehicle_id)
            store.documents.unlink_vehicle(actor.workshop_id, document_id, vehicle_id)

    def _today(self) -> date:
        return self._clock().astimezone(self._zone).date()

    def _entry(self, action: str, document: Document, actor: Principal) -> AuditEntry:
        """Con el taller del documento, que no siempre es el de quien lo hace."""
        return AuditEntry(
            action, document.id, actor.account_id, document.workshop_id, self._clock()
        )


def visible_document(store: DocumentsStore, actor: Principal, document_id: str) -> Document:
    """Suyo o compartido (WKS-R006). Lo demas, como si no existiera (WKS-R004)."""
    document = store.documents.get(actor.workshop_id, document_id)
    if document is None:
        raise DocumentNotFoundError
    return document


def chosen_brands(store: DocumentsStore, names: Collection[str]) -> tuple[Brand, ...]:
    """Como salen en la lista de `vehicles`. Una que no tenga ningun modelo no existe."""
    found = store.brands.find(names)
    if any(name not in found for name in names):
        raise ChosenBrandNotFoundError
    return tuple(Brand(*found[name]) for name in names)


def _of_own_workshop(store: DocumentsStore, actor: Principal, document_id: str) -> Document:
    document = visible_document(store, actor, document_id)
    document.ensure_belongs_to(actor.workshop_id)
    return document


def _noticed(document: Document, cars: Mapping[str, str]) -> tuple[NoticedCar, ...]:
    """Los archivados no salen: ya no avisan."""
    active = (NoticedCar(each, cars[each]) for each in document.vehicle_ids if each in cars)
    return tuple(sorted(active, key=lambda car: (car.alias, car.id)))


def _with_those_above(category_id: str, parents: Mapping[str, str | None]) -> Iterator[str]:
    each: str | None = category_id
    while each is not None:
        yield each
        each = parents[each]
