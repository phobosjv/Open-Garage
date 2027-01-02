"""Repositorios de `obd` sobre SQLite. Devuelven entidades de dominio (PERS-R005).

`brand_key`, `system` y `search_key` solo existen aqui: sirven para comparar, buscar y ordenar.
Las notas llevan siempre el taller en la consulta (WKS-R003).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import asdict

import sqlalchemy as sa
from sqlalchemy.orm import Session as DbSession
from sqlalchemy.orm import load_only

from app.contexts.obd.adapters.tables import TroubleCodeNoteRow, TroubleCodeRow
from app.contexts.obd.domain.note import TroubleCodeNote, TroubleCodeNoteNotFoundError
from app.contexts.obd.domain.query import CodeQuery, search_key
from app.contexts.obd.domain.trouble_code import (
    CodeSummary,
    TroubleCode,
    TroubleCodeExistsError,
    TroubleCodeNotFoundError,
)
from app.contexts.obd.domain.values import Cause, CodeKey, Likelihood, Origin, Symptom, Text
from app.contexts.obd.ports.repositories import (
    ObdTransaction,
    TroubleCodeNoteRepository,
    TroubleCodeRepository,
)
from app.platform.audit import SqlAuditLog
from app.platform.db import fetch_page, rejection_as, store_transaction
from app.shared.audit import AuditLog
from app.shared.pagination import Page, PagedResult

_EXISTS = "UNIQUE constraint failed: trouble_code.code, trouble_code.brand_key"
# Lo que se ve en una lista: asi no se leen las descripciones.
_SUMMARY = load_only(
    TroubleCodeRow.id, TroubleCodeRow.code, TroubleCodeRow.brand, TroubleCodeRow.title
)


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)


def _texts(value: str) -> frozenset[Text]:
    return frozenset(Text(name) for name in json.loads(value))


def _to_values(code: TroubleCode) -> dict[str, object]:
    return {
        "id": code.id,
        "code": code.code,
        "brand": code.brand,
        "brand_key": code.brand_key,
        "system": code.system,
        "title": code.title,
        "title_en": code.title_en,
        "description": code.description,
        "description_en": code.description_en,
        "causes": _json([asdict(cause) for cause in code.causes]),
        "symptoms": _json([asdict(symptom) for symptom in code.symptoms]),
        "search_key": search_key(code.title, code.title_en),
        "origin": code.origin,
        "translated": _json(sorted(code.translated)),
        "edited": _json(sorted(code.edited)),
        "edited_at": code.edited_at,
        "catalog_version": code.catalog_version,
    }


def _cause(item: dict[str, str | None]) -> Cause:
    likelihood = item["likelihood"]
    return Cause(str(item["text"]), Likelihood(likelihood) if likelihood else None, item["text_en"])


def _to_code(row: TroubleCodeRow) -> TroubleCode:
    return TroubleCode(
        id=row.id,
        code=row.code,
        brand=row.brand,
        title=row.title,
        title_en=row.title_en,
        description=row.description,
        description_en=row.description_en,
        causes=tuple(_cause(item) for item in json.loads(row.causes)),
        symptoms=tuple(Symptom(item["text"], item["text_en"]) for item in json.loads(row.symptoms)),
        origin=Origin(row.origin),
        translated=_texts(row.translated),
        edited=_texts(row.edited),
        edited_at=row.edited_at,
        catalog_version=row.catalog_version,
    )


def _to_summary(row: TroubleCodeRow) -> CodeSummary:
    return CodeSummary(id=row.id, code=row.code, brand=row.brand, title=row.title)


def _matching(query: CodeQuery) -> list[sa.ColumnElement[bool]]:
    """Cada palabra, como principio de alguna palabra de los titulos (obd_spec.md, «Buscar»)."""
    row = TroubleCodeRow
    if query.code_beginning is not None:
        return [row.code.startswith(query.code_beginning, autoescape=True)]
    words = sa.literal(" ").concat(row.search_key)
    return [words.contains(f" {word}", autoescape=True) for word in query.words]


class SqlTroubleCodeRepository:
    def __init__(self, db: DbSession) -> None:
        self._db = db

    def search(self, query: CodeQuery, page: Page) -> PagedResult[CodeSummary]:
        row = TroubleCodeRow
        found = sa.select(row).options(_SUMMARY).where(*_matching(query))
        ordered = found.order_by(row.code, row.brand_key, row.id)
        return fetch_page(self._db, ordered, page, _to_summary)

    def get(self, code_id: str) -> TroubleCode | None:
        row = self._db.get(TroubleCodeRow, code_id)
        return None if row is None else _to_code(row)

    def find(self, key: CodeKey) -> TroubleCode | None:
        row = TroubleCodeRow
        same = sa.select(row).where(row.code == key.code, row.brand_key == key.brand_key)
        found = self._db.scalar(same)
        return None if found is None else _to_code(found)

    def add(self, trouble_code: TroubleCode) -> None:
        with rejection_as(TroubleCodeExistsError(), _EXISTS):
            self._db.execute(sa.insert(TroubleCodeRow).values(**_to_values(trouble_code)))

    def update(self, trouble_code: TroubleCode) -> None:
        query = sa.update(TroubleCodeRow).where(TroubleCodeRow.id == trouble_code.id)
        returning = query.values(**_to_values(trouble_code)).returning(TroubleCodeRow.id)
        if self._db.scalar(returning) is None:
            raise TroubleCodeNotFoundError

    def delete(self, code_id: str) -> None:
        query = sa.delete(TroubleCodeRow).where(TroubleCodeRow.id == code_id)
        if self._db.scalar(query.returning(TroubleCodeRow.id)) is None:
            raise TroubleCodeNotFoundError


def _to_note(row: TroubleCodeNoteRow) -> TroubleCodeNote:
    return TroubleCodeNote(
        id=row.id,
        workshop_id=row.workshop_id,
        code=row.code,
        brand_key=row.brand_key,
        author_id=row.author_id,
        text=row.text,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _is(workshop_id: str, note_id: str) -> sa.ColumnElement[bool]:
    return sa.and_(TroubleCodeNoteRow.workshop_id == workshop_id, TroubleCodeNoteRow.id == note_id)


class SqlTroubleCodeNoteRepository:
    def __init__(self, db: DbSession) -> None:
        self._db = db

    def list_page(self, workshop_id: str, key: CodeKey, page: Page) -> PagedResult[TroubleCodeNote]:
        row = TroubleCodeNoteRow
        query = sa.select(row).where(
            row.workshop_id == workshop_id, row.code == key.code, row.brand_key == key.brand_key
        )
        return fetch_page(self._db, query.order_by(row.created_at, row.id), page, _to_note)

    def get(self, workshop_id: str, note_id: str) -> TroubleCodeNote | None:
        row = self._db.scalar(sa.select(TroubleCodeNoteRow).where(_is(workshop_id, note_id)))
        return None if row is None else _to_note(row)

    def add(self, note: TroubleCodeNote) -> None:
        self._db.execute(sa.insert(TroubleCodeNoteRow).values(**asdict(note)))

    def update(self, note: TroubleCodeNote) -> None:
        query = sa.update(TroubleCodeNoteRow).where(_is(note.workshop_id, note.id))
        returning = query.values(**asdict(note)).returning(TroubleCodeNoteRow.id)
        if self._db.scalar(returning) is None:
            raise TroubleCodeNoteNotFoundError

    def delete(self, workshop_id: str, note_id: str) -> None:
        query = sa.delete(TroubleCodeNoteRow).where(_is(workshop_id, note_id))
        if self._db.scalar(query.returning(TroubleCodeNoteRow.id)) is None:
            raise TroubleCodeNoteNotFoundError


class SqlObdStore:
    def __init__(self, db: DbSession) -> None:
        self.codes: TroubleCodeRepository = SqlTroubleCodeRepository(db)
        self.notes: TroubleCodeNoteRepository = SqlTroubleCodeNoteRepository(db)
        self.audit: AuditLog = SqlAuditLog(db)


def obd_transaction(
    open_session: Callable[[], AbstractContextManager[DbSession]],
) -> ObdTransaction:
    return store_transaction(open_session, SqlObdStore)
