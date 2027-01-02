"""Lo que un taller apunta sobre un codigo de averia, privado del taller (OBD-R006, OBD-R007)."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime

from app.contexts.obd.domain.values import CodeKey, invalid, several_lines
from app.shared.errors import NotFoundError, PermissionDeniedError
from app.shared.ids import new_id
from app.shared.principal import Principal, Role

MAX_TEXT_LENGTH = 4_000


class TroubleCodeNoteNotFoundError(NotFoundError):
    """El mismo aviso si no existe que si es de otro taller o de otro codigo (WKS-R004)."""

    def __init__(self) -> None:
        super().__init__("No se encontró la nota")


def _valid_text(text: str) -> str:
    cleaned = several_lines(text)
    if not 1 <= len(cleaned) <= MAX_TEXT_LENGTH:
        raise invalid(f"La nota debe tener entre 1 y {MAX_TEXT_LENGTH} caracteres", "text")
    return cleaned


@dataclass(frozen=True, kw_only=True)
class TroubleCodeNote:
    """Va con el codigo y la marca, no con la ficha: sobrevive a que se borre (OBD-R006).

    El texto no sale al mostrar el objeto en un registro (DATA-R002).
    """

    id: str
    workshop_id: str
    code: str
    brand_key: str
    author_id: str
    text: str = field(repr=False)
    created_at: datetime
    updated_at: datetime | None = None

    @classmethod
    def create(
        cls, workshop_id: str, key: CodeKey, author_id: str, text: str, now: datetime
    ) -> TroubleCodeNote:
        return cls(
            id=new_id(),
            workshop_id=workshop_id,
            code=key.code,
            brand_key=key.brand_key,
            author_id=author_id,
            text=_valid_text(text),
            created_at=now,
        )

    @property
    def key(self) -> CodeKey:
        return CodeKey(self.code, self.brand_key)

    def is_written_by(self, actor: Principal) -> bool:
        return self.author_id == actor.account_id

    def ensure_changeable_by(self, actor: Principal) -> None:
        """Ni el responsable: pareceria escrita por otra persona (OBD-R007)."""
        if not self.is_written_by(actor):
            raise PermissionDeniedError

    def ensure_deletable_by(self, actor: Principal) -> None:
        if not self.is_written_by(actor):
            actor.require_role(Role.OWNER, Role.ADMIN)

    def changed(self, text: str, now: datetime) -> TroubleCodeNote:
        """Si queda igual, no cuenta como modificada."""
        cleaned = _valid_text(text)
        return self if cleaned == self.text else replace(self, text=cleaned, updated_at=now)
