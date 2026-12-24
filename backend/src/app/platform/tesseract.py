"""OCR con Tesseract, en este equipo y sin conexion (ADR-0005)."""

from __future__ import annotations

from collections.abc import Iterator
from itertools import groupby
from operator import itemgetter
from pathlib import Path

from app.platform.programs import run_program
from app.shared.programs import Engine, StopRequested

_TESSERACT = "tesseract"
# Con lo que se tarda en dibujarla, un minuto por pagina.
_READING_SECONDS = 40
_QUESTION_SECONDS = 10
# Averigua si esta girada antes de leer. Para eso necesita sus propios datos: `osd`.
_FIND_ORIENTATION = ("--psm", "1")
_ORIENTATION_DATA = "osd"
# Por debajo, en una foto sin letras aparecen palabras inventadas.
_MIN_CONFIDENCE = 60
_COLUMNS = 12
_LINE_COLUMNS = slice(2, 5)  # bloque, parrafo y linea


class OcrNotReadyError(Exception):
    """Falta Tesseract o alguno de los idiomas de `OCR_LANGS`."""


class TesseractOcr:
    def __init__(self, langs: str) -> None:
        self._langs = langs

    @property
    def engine(self) -> Engine:
        installed = self._ask("--list-langs").split()
        if not {*self._langs.split("+"), _ORIENTATION_DATA}.issubset(installed):
            raise OcrNotReadyError
        # «tesseract 5.5.0», y despues las de sus bibliotecas.
        return Engine(_TESSERACT, self._ask("--version").split()[1])

    def extract_text(self, image: Path, stop_requested: StopRequested) -> str:
        command = [_TESSERACT, str(image), "stdout", "-l", self._langs, *_FIND_ORIENTATION, "tsv"]
        output = run_program(command, _READING_SECONDS, stop_requested)
        return "\n".join(_lines(output.text.decode("utf-8", "replace")))

    def _ask(self, question: str) -> str:
        answer = run_program([_TESSERACT, question], _QUESTION_SECONDS, lambda: False)
        return answer.text.decode("utf-8", "replace")


def _lines(table: str) -> Iterator[str]:
    """Una fila por palabra, con su sitio, su seguridad y su texto."""
    rows = [row.split("\t") for row in table.split("\n")[1:]]
    words = [
        (row[_LINE_COLUMNS], row[-1])
        for row in rows
        if len(row) == _COLUMNS and row[-1].strip() and float(row[-2]) >= _MIN_CONFIDENCE
    ]
    for _, line in groupby(words, key=itemgetter(0)):
        yield " ".join(word for _, word in line)
