"""Lo que un taller escribe sobre un documento, propio o compartido (DOC-R006, DOC-R015)."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import NotRequired, TypedDict, Unpack

from app.shared.errors import NotFoundError, PermissionDeniedError, ValidationError
from app.shared.ids import new_id
from app.shared.principal import Principal, Role

MAX_TEXT_LENGTH = 4_000
MAX_PAGE = 99_999


class AnnotationNotFoundError(NotFoundError):
    """El mismo aviso si no existe que si es de otro taller (WKS-R004)."""

    def __init__(self) -> None:
        super().__init__("No se encontró la anotación")


class NewAnnotation(TypedDict):
    text: str
    page: NotRequired[int | None]


class AnnotationChanges(TypedDict, total=False):
    """Lo que no esta no cambia. `None` quita la pagina. Quien la escribio no se puede cambiar."""

    text: str
    page: int | None


def _valid_text(text: str) -> str:
    cleaned = text.strip()
    if not 1 <= len(cleaned) <= MAX_TEXT_LENGTH:
        raise ValidationError(
            f"La anotación debe tener entre 1 y {MAX_TEXT_LENGTH} caracteres", {"fields": ["text"]}
        )
    return cleaned


def _ensure_possible_page(page: int | None) -> None:
    """No se sabe cuantas paginas tiene el documento: solo se descarta lo imposible."""
    if page is not None and not 1 <= page <= MAX_PAGE:
        raise ValidationError(f"La página debe estar entre 1 y {MAX_PAGE}", {"fields": ["page"]})


@dataclass(frozen=True, kw_only=True)
class Annotation:
    """El texto no sale al mostrar el objeto en un registro (DATA-R002)."""

    id: str
    workshop_id: str
    document_id: str
    author_id: str
    text: str = field(repr=False)
    page: int | None = None
    created_at: datetime
    updated_at: datetime | None = None

    @classmethod
    def create(
        cls,
        workshop_id: str,
        document_id: str,
        author_id: str,
        now: datetime,
        **data: Unpack[NewAnnotation],
    ) -> Annotation:
        return cls(
            id=new_id(),
            workshop_id=workshop_id,
            document_id=document_id,
            author_id=author_id,
            created_at=now,
            **data,
        )._checked()

    def is_written_by(self, actor: Principal) -> bool:
        return self.author_id == actor.account_id

    def ensure_changeable_by(self, actor: Principal) -> None:
        """Ni el responsable: pareceria escrito por otra persona (DOC-R015)."""
        if not self.is_written_by(actor):
            raise PermissionDeniedError

    def ensure_deletable_by(self, actor: Principal) -> None:
        if not self.is_written_by(actor):
            actor.require_role(Role.OWNER, Role.ADMIN)

    def changed(self, changes: AnnotationChanges, now: datetime) -> Annotation:
        """Si queda igual, no cuenta como modificada."""
        changed = replace(self, **changes)._checked()
        return self if changed == self else replace(changed, updated_at=now)

    def _checked(self) -> Annotation:
        _ensure_possible_page(self.page)
        return replace(self, text=_valid_text(self.text))
