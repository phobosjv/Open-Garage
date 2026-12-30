"""Lo que `documents` necesita guardar y como lo pide (ARCH-R003)."""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from contextlib import AbstractContextManager
from datetime import date
from typing import Protocol

from app.contexts.documents.domain.annotation import Annotation
from app.contexts.documents.domain.document import Document, StoredFile
from app.contexts.documents.domain.settings import DocumentSettings
from app.contexts.documents.ports.preparation import PreparationQueue, PreparationRepository
from app.contexts.documents.ports.search import (
    CategoryNames,
    DocumentFilters,
    DocumentSearch,
    VehicleNames,
)
from app.shared.audit import AuditLog
from app.shared.events import EventPublisher
from app.shared.pagination import Page, PagedResult


class DocumentRepository(Protocol):
    """Lo que ve un taller es lo suyo y lo compartido (WKS-R006).

    `add` y `update` lanzan ConflictError si el fichero esta repetido, y ValidationError si no
    existe la categoria, un modelo o un coche. `update` y `delete`, NotFoundError si el
    documento no existe o es de otro taller.
    """

    def list_page(
        self, workshop_id: str, filters: DocumentFilters, page: Page
    ) -> PagedResult[Document]:
        """Del mas reciente al mas antiguo."""

    def get(self, workshop_id: str, document_id: str) -> Document | None: ...
    def get_many(self, workshop_id: str, ids: Collection[str]) -> Mapping[str, Document]:
        """Solo los que ve el taller."""

    def count_by_category(self, workshop_id: str, filters: DocumentFilters) -> Mapping[str, int]:
        """Los de cada una, sin sumar los de sus subcategorias. La que no tiene no aparece."""

    def find_same_file(self, workshop_id: str, content_hash: str) -> Document | None:
        """Solo entre lo que ve el taller, y primero lo suyo (DOC-R008)."""

    def find_shared(self, file_id: str) -> str | None:
        """El documento que ya comparte ese fichero, sea de quien sea."""

    def add(self, document: Document) -> Document:
        """Si ese contenido ya esta guardado, lo devuelve con ese fichero: el suyo sobra."""

    def update(self, document: Document) -> None:
        """Todo menos los coches, que tienen sus propias operaciones."""

    def delete(self, workshop_id: str, document_id: str) -> StoredFile | None:
        """Devuelve su fichero si ya no lo usa nadie: hay que borrarlo del disco (DOC-R008)."""

    def link_vehicle(self, workshop_id: str, document_id: str, vehicle_id: str) -> None:
        """Lanza NotFoundError si el coche no existe o es de otro taller."""

    def unlink_vehicle(self, workshop_id: str, document_id: str, vehicle_id: str) -> None: ...
    def list_expiring(
        self,
        workshop_id: str,
        until: date,
        active_cars: Collection[str],
        page: Page,
        vehicle_id: str | None = None,
    ) -> PagedResult[Document]:
        """Los suyos que avisan: fuera de la papelera, sin tapar y que caducan hasta `until`.

        Sin coches, o con alguno de `active_cars` (DOC-R019). Del que caduca antes al que
        caduca despues y, el mismo dia, del que se subio antes.
        """

    def is_covered(
        self, workshop_id: str, document: Document, active_cars: Collection[str]
    ) -> bool:
        """Si otro documento del taller lo tapa, o si tiene coches y ninguno esta activo."""


class AnnotationRepository(Protocol):
    """Cada taller alcanza solo las suyas, aunque el documento sea compartido (DOC-R006).

    No comprueba que el taller vea el documento: eso se hace antes de llegar aqui. `update` y
    `delete` lanzan NotFoundError si no existe o es de otro taller.
    """

    def list_page(self, workshop_id: str, document_id: str, page: Page) -> PagedResult[Annotation]:
        """Primero las que no tienen pagina, despues por pagina."""

    def get(self, workshop_id: str, annotation_id: str) -> Annotation | None: ...
    def add(self, annotation: Annotation) -> None: ...
    def update(self, annotation: Annotation) -> None: ...
    def delete(self, workshop_id: str, annotation_id: str) -> None: ...


class SettingsRepository(Protocol):
    def get(self) -> DocumentSettings | None:
        """None si nadie los ha cambiado: valen los de la configuracion."""

    def save(self, settings: DocumentSettings) -> None: ...


class CategoryBranch(Protocol):
    """El arbol de categorias. Es de `taxonomy`: aqui solo se filtra y se cuenta por el."""

    def ids(self, category_id: str) -> Sequence[str]:
        """Vacio si no existe."""

    def parents(self) -> Mapping[str, str | None]:
        """De quien cuelga cada una. None en las principales."""


class AuthorNames(Protocol):
    """Como se llama cada cuenta. Son de `identity`: aqui solo se muestran."""

    def of(self, account_ids: Collection[str]) -> Mapping[str, str]: ...


class VehicleBrands(Protocol):
    """Las marcas que tienen algun modelo. Son de `vehicles`: aqui solo se eligen (VEH-R006)."""

    def find(self, names: Collection[str]) -> Mapping[str, tuple[str, str]]:
        """De cada nombre que exista: como sale en la lista y su forma de compararlo."""


class ActiveCars(Protocol):
    """Los coches del taller que no estan archivados. Son de `vehicles` (DOC-R019)."""

    def aliases(self, workshop_id: str) -> Mapping[str, str]:
        """El alias de cada uno, por su identificador."""


class DocumentsStore(Protocol):
    """Todo dentro de una misma transaccion (DATA-R009)."""

    documents: DocumentRepository
    annotations: AnnotationRepository
    settings: SettingsRepository
    search: DocumentSearch
    branch: CategoryBranch
    category_names: CategoryNames
    vehicle_names: VehicleNames
    brands: VehicleBrands
    cars: ActiveCars
    authors: AuthorNames
    preparations: PreparationRepository
    queue: PreparationQueue
    audit: AuditLog
    events: EventPublisher


DocumentsTransaction = Callable[[], AbstractContextManager[DocumentsStore]]
