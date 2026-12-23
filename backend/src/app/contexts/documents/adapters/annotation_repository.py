"""Repositorio de anotaciones sobre SQLite. Toda consulta lleva el taller (WKS-R003, DOC-R006)."""

from __future__ import annotations

from dataclasses import asdict

import sqlalchemy as sa
from sqlalchemy.orm import Session as DbSession

from app.contexts.documents.adapters.tables import AnnotationRow
from app.contexts.documents.domain.annotation import Annotation, AnnotationNotFoundError
from app.platform.db import fetch_page
from app.shared.pagination import Page, PagedResult


def _to_annotation(row: AnnotationRow) -> Annotation:
    return Annotation(
        id=row.id,
        workshop_id=row.workshop_id,
        document_id=row.document_id,
        author_id=row.author_id,
        text=row.text,
        page=row.page,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _is(workshop_id: str, annotation_id: str) -> sa.ColumnElement[bool]:
    return sa.and_(AnnotationRow.workshop_id == workshop_id, AnnotationRow.id == annotation_id)


class SqlAnnotationRepository:
    def __init__(self, db: DbSession) -> None:
        self._db = db

    def list_page(self, workshop_id: str, document_id: str, page: Page) -> PagedResult[Annotation]:
        row = AnnotationRow
        query = sa.select(row).where(row.workshop_id == workshop_id, row.document_id == document_id)
        # Para SQLite, lo que no tiene pagina va delante de la primera.
        order = (row.page, row.created_at, row.id)
        return fetch_page(self._db, query.order_by(*order), page, _to_annotation)

    def get(self, workshop_id: str, annotation_id: str) -> Annotation | None:
        row = self._db.scalar(sa.select(AnnotationRow).where(_is(workshop_id, annotation_id)))
        return None if row is None else _to_annotation(row)

    def add(self, annotation: Annotation) -> None:
        self._db.execute(sa.insert(AnnotationRow).values(**asdict(annotation)))

    def update(self, annotation: Annotation) -> None:
        query = sa.update(AnnotationRow).where(_is(annotation.workshop_id, annotation.id))
        returning = query.values(**asdict(annotation)).returning(AnnotationRow.id)
        if self._db.scalar(returning) is None:
            raise AnnotationNotFoundError

    def delete(self, workshop_id: str, annotation_id: str) -> None:
        query = sa.delete(AnnotationRow).where(_is(workshop_id, annotation_id))
        if self._db.scalar(query.returning(AnnotationRow.id)) is None:
            raise AnnotationNotFoundError
