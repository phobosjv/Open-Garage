"""Textos escritos por personas. Un error nunca repite lo escrito (DATA-R002)."""

from __future__ import annotations

import unicodedata

from app.shared.errors import ValidationError


def plain(text: str) -> str:
    """En minusculas y sin tildes, para comparar u ordenar. La «ñ» queda como «n»."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).lower()


def one_line(text: str, field: str, label: str, max_length: int) -> str:
    """Sin espacios de sobra. Solo con signos no serviria para reconocer nada."""
    cleaned = " ".join(text.split())
    if len(cleaned) > max_length or not any(char.isalnum() for char in cleaned):
        raise ValidationError(
            f"{label} debe tener entre 1 y {max_length} caracteres, con alguna letra o número",
            {"fields": [field]},
        )
    return cleaned


def several_lines(text: str, field: str, label: str, max_length: int) -> str | None:
    """Conserva los saltos de linea. En blanco es lo mismo que no escribir nada.

    `label` llega hasta el verbo, que depende de el: «Las notas no pueden».
    """
    cleaned = text.strip()
    if len(cleaned) > max_length:
        raise ValidationError(f"{label} pasar de {max_length} caracteres", {"fields": [field]})
    return cleaned or None
