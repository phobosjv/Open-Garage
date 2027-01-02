"""Codigos y notas inventados para las pruebas de `obd`. El catalogo de partida no esta."""

from __future__ import annotations

from datetime import UTC, datetime

from app.contexts.obd.domain.note import TroubleCodeNote
from app.contexts.obd.domain.query import CodeQuery
from app.contexts.obd.domain.trouble_code import TroubleCode
from app.contexts.obd.domain.values import CodeKey, Origin, Text
from app.contexts.obd.ports.repositories import ObdTransaction
from app.shared.ids import new_id
from app.shared.pagination import Page

NOW = datetime(2027, 1, 2, 10, 0, tzinfo=UTC)
ALL = Page(limit=100, offset=0)


def a_code(
    code: str,
    brand: str | None = None,
    *,
    title: str = "Fallo inventado",
    title_en: str | None = None,
) -> TroubleCode:
    """Como uno del catalogo: genericos de OBDex y de marca de la lista."""
    return TroubleCode(
        id=new_id(),
        code=code,
        brand=brand,
        title=title,
        title_en=title_en,
        origin=Origin.OBDEX if brand is None else Origin.MANUFACTURER_LIST,
        translated=frozenset({Text.TITLE}) if title_en else frozenset(),
        catalog_version="1",
    )


def add_codes(obd: ObdTransaction, *codes: TroubleCode) -> None:
    with obd() as store:
        for code in codes:
            store.codes.add(code)


def found(obd: ObdTransaction, text: str | None, page: Page = ALL) -> list[tuple[str, str | None]]:
    """El codigo y la marca de lo que sale al buscar, en orden."""
    with obd() as store:
        result = store.codes.search(CodeQuery.parse(text), page)
    return [(summary.code, summary.brand) for summary in result.items]


def a_note(
    workshop_id: str, author_id: str, key: CodeKey, text: str = "Era la bobina", at: datetime = NOW
) -> TroubleCodeNote:
    return TroubleCodeNote.create(workshop_id, key, author_id, text, at)


def add_notes(obd: ObdTransaction, *notes: TroubleCodeNote) -> None:
    with obd() as store:
        for note in notes:
            store.notes.add(note)


def notes_of(obd: ObdTransaction, workshop_id: str, key: CodeKey) -> list[TroubleCodeNote]:
    with obd() as store:
        return list(store.notes.list_page(workshop_id, key, ALL).items)
