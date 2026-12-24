"""Los indices de busqueda, y los disparadores que los mantienen al dia (E8, ADR-0020).

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-24 13:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Sin mayusculas ni tildes.
_TOKENIZER = "tokenize='unicode61 remove_diacritics 2'"

_FORGET_TEXT = (
    "INSERT INTO document_text_index(document_text_index, rowid, text) "
    "VALUES ('delete', old.id, old.text);"
)
_ADD_TEXT = "INSERT INTO document_text_index(rowid, text) VALUES (new.id, new.text);"
_ADD_DETAILS = (
    "INSERT INTO document_details_index(title, description, original_name, document_id) "
    "VALUES (new.title, new.description, new.original_name, new.id);"
)
_FORGET_DETAILS = "DELETE FROM document_details_index WHERE document_id = old.id;"
_ADD_ANNOTATION = "INSERT INTO annotation_index(text, annotation_id) VALUES (new.text, new.id);"
_FORGET_ANNOTATION = "DELETE FROM annotation_index WHERE annotation_id = old.id;"

# Al corregir un documento se guardan todos sus datos, hayan cambiado o no.
_DETAILS_CHANGE = (
    "old.title IS NOT new.title OR old.description IS NOT new.description "
    "OR old.original_name IS NOT new.original_name"
)

_INDEXES = ("document_text_index", "document_details_index", "annotation_index")
_TRIGGERS = {
    "document_chunk_added": f"AFTER INSERT ON document_chunk BEGIN {_ADD_TEXT} END",
    "document_chunk_changed": (
        "AFTER UPDATE OF text ON document_chunk WHEN old.text IS NOT new.text "
        f"BEGIN {_FORGET_TEXT} {_ADD_TEXT} END"
    ),
    "document_chunk_deleted": f"AFTER DELETE ON document_chunk BEGIN {_FORGET_TEXT} END",
    "document_added": f"AFTER INSERT ON document BEGIN {_ADD_DETAILS} END",
    "document_changed": (
        f"AFTER UPDATE OF title, description, original_name ON document WHEN {_DETAILS_CHANGE} "
        f"BEGIN {_FORGET_DETAILS} {_ADD_DETAILS} END"
    ),
    "document_deleted": f"AFTER DELETE ON document BEGIN {_FORGET_DETAILS} END",
    "annotation_added": f"AFTER INSERT ON annotation BEGIN {_ADD_ANNOTATION} END",
    "annotation_changed": (
        "AFTER UPDATE OF text ON annotation WHEN old.text IS NOT new.text "
        f"BEGIN {_FORGET_ANNOTATION} {_ADD_ANNOTATION} END"
    ),
    "annotation_deleted": f"AFTER DELETE ON annotation BEGIN {_FORGET_ANNOTATION} END",
}


def upgrade() -> None:
    _create_indexes()
    _index_what_there_is()
    for name, action in _TRIGGERS.items():
        op.execute(f"CREATE TRIGGER {name} {action}")


def _create_indexes() -> None:
    # Lee el texto de las propias paginas: no guarda otra copia.
    op.execute(
        "CREATE VIRTUAL TABLE document_text_index USING fts5("
        f"text, content='document_chunk', content_rowid='id', {_TOKENIZER})"
    )
    # Estas dos si: sus tablas no tienen un numero que las identifique siempre.
    op.execute(
        "CREATE VIRTUAL TABLE document_details_index USING fts5("
        f"title, description, original_name, document_id UNINDEXED, {_TOKENIZER})"
    )
    op.execute(
        "CREATE VIRTUAL TABLE annotation_index USING fts5("
        f"text, annotation_id UNINDEXED, {_TOKENIZER})"
    )
    # Lo borrado de una anotacion no se queda en el indice. En los otros tardaria demasiado.
    op.execute("INSERT INTO annotation_index(annotation_index, rank) VALUES ('secure-delete', 1)")


def _index_what_there_is() -> None:
    op.execute("INSERT INTO document_text_index(document_text_index) VALUES ('rebuild')")
    op.execute(
        "INSERT INTO document_details_index(title, description, original_name, document_id) "
        "SELECT title, description, original_name, id FROM document"
    )
    op.execute("INSERT INTO annotation_index(text, annotation_id) SELECT text, id FROM annotation")


def downgrade() -> None:
    for name in _TRIGGERS:
        op.execute(f"DROP TRIGGER {name}")
    for name in _INDEXES:
        op.execute(f"DROP TABLE {name}")
