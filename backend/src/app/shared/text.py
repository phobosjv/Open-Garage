"""Textos escritos por personas."""

from __future__ import annotations

import unicodedata


def plain(text: str) -> str:
    """En minusculas y sin tildes, para comparar u ordenar. La «ñ» queda como «n»."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).lower()
