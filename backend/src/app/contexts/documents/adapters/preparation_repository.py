"""El texto de los documentos sobre SQLite."""

from __future__ import annotations

from collections.abc import Collection, Mapping

import sqlalchemy as sa
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session as DbSession

from app.contexts.documents.adapters.tables import (
    DocumentChunkRow,
    DocumentPreparationRow,
    DocumentRow,
)
from app.contexts.documents.adapters.visibility import is_visible_to
from app.contexts.documents.domain.document import Document
from app.contexts.documents.domain.preparation import PageText, PreparationResult, PreparedText
from app.contexts.documents.ports.repositories import DocumentRepository


def _is_from(workshop_id: str, document_id: str) -> sa.ColumnElement[bool]:
    chunk = DocumentChunkRow
    return sa.and_(chunk.workshop_id == workshop_id, chunk.document_id == document_id)


def _has_a_page(condition: sa.ColumnElement[bool]) -> sa.Exists:
    """Dentro de una consulta sobre lo que se ha sacado de los documentos."""
    its_page = DocumentChunkRow.document_id == DocumentPreparationRow.document_id
    return sa.exists().where(its_page, condition)


def _to_values(page: PageText) -> dict[str, object]:
    source = page.source
    return {
        "text": page.text,
        "origin": None if source is None else source.origin,
        "engine": None if source is None else source.engine.name,
        "engine_version": None if source is None else source.engine.version,
        "extracted_at": None if source is None else source.extracted_at,
        "is_readable": page.is_readable,
    }


class SqlPreparationRepository:
    def __init__(self, db: DbSession, documents: DocumentRepository) -> None:
        self._db = db
        self._documents = documents

    def find(self, document_id: str) -> Document | None:
        """El taller sale del propio documento."""
        query = sa.select(DocumentRow.workshop_id).where(DocumentRow.id == document_id)
        workshop_id = self._db.scalar(query)
        return None if workshop_id is None else self._documents.get(workshop_id, document_id)

    def results(
        self, workshop_id: str, document_ids: Collection[str]
    ) -> Mapping[str, PreparationResult]:
        row, chunk, document = DocumentPreparationRow, DocumentChunkRow, DocumentRow
        query = sa.select(
            row, _has_a_page(chunk.origin.is_(None)), _has_a_page(chunk.is_readable.is_(False))
        )
        query = query.join(document, document.id == row.document_id)
        asked = row.document_id.in_(document_ids)
        found = self._db.execute(query.where(asked, is_visible_to(workshop_id)))
        return {
            each.document_id: PreparationResult(
                has_text=each.has_text,
                is_partial=each.is_partial or lacks_a_page,
                has_pdf=each.has_pdf,
                has_unread_pages=has_unread_pages,
            )
            for each, has_unread_pages, lacks_a_page in found
        }

    def replace(self, workshop_id: str, document_id: str, result: PreparedText) -> bool:
        if not self._exists(workshop_id, document_id):
            return False
        self._db.execute(sa.delete(DocumentChunkRow).where(_is_from(workshop_id, document_id)))
        owner = {"workshop_id": workshop_id, "document_id": document_id}
        pages = [{**owner, "position": page.position, **_to_values(page)} for page in result.pages]
        if pages:
            self._db.execute(sa.insert(DocumentChunkRow), pages)
        values = {
            "has_text": result.has_text,
            "is_partial": result.is_partial,
            "has_pdf": result.has_pdf,
        }
        row = sqlite_insert(DocumentPreparationRow).values(document_id=document_id, **values)
        self._db.execute(row.on_conflict_do_update(index_elements=["document_id"], set_=values))
        return True

    def next_unread(self, workshop_id: str, document_id: str) -> int | None:
        waits_for_ocr = sa.and_(
            _is_from(workshop_id, document_id), DocumentChunkRow.origin.is_(None)
        )
        return self._db.scalar(
            sa.select(sa.func.min(DocumentChunkRow.position)).where(waits_for_ocr)
        )

    def save_page(self, workshop_id: str, document_id: str, page: PageText) -> bool:
        chunk, row = DocumentChunkRow, DocumentPreparationRow
        this_page = sa.and_(_is_from(workshop_id, document_id), chunk.position == page.position)
        query = sa.update(chunk).where(this_page).values(**_to_values(page))
        if self._db.scalar(query.returning(chunk.id)) is None:
            return False
        self._db.execute(
            sa.update(row)
            .where(row.document_id == document_id)
            .values(has_text=sa.or_(row.has_text, sa.literal(bool(page.text))))
        )
        return True

    def forget_unreadable(self, workshop_id: str, document_id: str) -> bool:
        chunk = DocumentChunkRow
        unreadable = sa.and_(_is_from(workshop_id, document_id), chunk.is_readable.is_(False))
        waiting = _to_values(PageText(position=1))
        query = sa.update(chunk).where(unreadable).values(**waiting).returning(chunk.id)
        return bool(self._db.scalars(query).all())

    def _exists(self, workshop_id: str, document_id: str) -> bool:
        document = DocumentRow
        query = sa.select(document.id).where(
            document.workshop_id == workshop_id, document.id == document_id
        )
        return self._db.scalar(query) is not None
