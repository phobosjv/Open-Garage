"""Lo que `documents` necesita guardar y como lo pide (ARCH-R003)."""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Protocol

from app.contexts.documents.domain.annotation import Annotation
from app.contexts.documents.domain.document import Document, DocumentKind, StoredFile
from app.contexts.documents.domain.settings import DocumentSettings
from app.contexts.documents.ports.preparation import PreparationQueue, PreparationRepository
from app.shared.audit import AuditLog
from app.shared.events import EventPublisher
from app.shared.pagination import Page, PagedResult


@dataclass(frozen=True, kw_only=True)
class DocumentFilters:
    category_ids: Collection[str] | None = None  # None: cualquiera
    kind: DocumentKind | None = None
    model_id: str | None = None
    vehicle_id: str | None = None
    only_own: bool = False
    only_shared: bool = False
    is_trashed: bool = False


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
    """Una categoria y sus subcategorias. Son de `taxonomy`: aqui solo se filtra por ellas."""

    def ids(self, category_id: str) -> Sequence[str]:
        """Vacio si no existe."""


class AuthorNames(Protocol):
    """Como se llama cada cuenta. Son de `identity`: aqui solo se muestran."""

    def of(self, account_ids: Collection[str]) -> Mapping[str, str]: ...


class DocumentsStore(Protocol):
    """Todo dentro de una misma transaccion (DATA-R009)."""

    documents: DocumentRepository
    annotations: AnnotationRepository
    settings: SettingsRepository
    branch: CategoryBranch
    authors: AuthorNames
    preparations: PreparationRepository
    queue: PreparationQueue
    audit: AuditLog
    events: EventPublisher


DocumentsTransaction = Callable[[], AbstractContextManager[DocumentsStore]]
