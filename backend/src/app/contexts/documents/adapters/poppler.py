"""Los PDF, con los programas de poppler: que texto traen y como se ve cada pagina."""

from __future__ import annotations

import re
from pathlib import Path

from app.contexts.documents.domain.preparation import (
    MAX_PAGES,
    Obstacle,
    PreparationFailedError,
)
from app.contexts.documents.ports.preparation import PdfTexts
from app.platform.programs import run_program
from app.shared.programs import (
    Engine,
    ProgramFailedError,
    ProgramFailure,
    StopRequested,
)

_TEXT_PROGRAM = "pdftotext"
_TEXT_SECONDS = 60
# Con lo que se tarda en leerla, un minuto por pagina.
_DRAWING_SECONDS = 20
_PAGE_END = "\f"

_DOTS_PER_INCH = 300
_POINTS_PER_INCH = 72
# Un plano a 300 ppp no cabria en la memoria.
_MAX_SIDE_PIXELS = 5_000

_CANNOT_OPEN = 1
_NEEDS_PASSWORD = "Incorrect password"  # noqa: S105
# El titulo va delante y lo pone quien hizo el PDF: solo vale la ultima.
_PAGE_COUNT = re.compile(rb"^Pages:\s+(\d+)", re.MULTILINE)
_PAGE_SIZE = re.compile(rb"^Page\s+\d+ size:\s+(\S+) x (\S+) pts", re.MULTILINE)


class PopplerPdfReader:
    def page_texts(self, pdf: Path, stop_requested: StopRequested) -> PdfTexts:
        _ensure_reachable(pdf)
        try:
            info = run_program(["pdfinfo", str(pdf)], _TEXT_SECONDS, stop_requested)
            count = int(_PAGE_COUNT.findall(info.text)[-1])
            command = [_TEXT_PROGRAM, "-enc", "UTF-8", "-l", str(MAX_PAGES), str(pdf), "-"]
            found = run_program(command, _TEXT_SECONDS, stop_requested)
        except ProgramFailedError as error:
            raise _explain(error) from None
        texts = found.text.decode("utf-8", "replace").split(_PAGE_END)
        expected = min(count, MAX_PAGES)
        missing = [""] * (expected - len(texts))
        return PdfTexts(
            texts=[*texts, *missing][:expected],
            engine=_engine(),
            has_more=count > MAX_PAGES,
        )

    def draw_page(self, pdf: Path, number: int, image: Path, stop_requested: StopRequested) -> None:
        _ensure_reachable(pdf)
        page = ["-f", str(number), "-l", str(number)]
        info = run_program(["pdfinfo", *page, str(pdf)], _DRAWING_SECONDS, stop_requested)
        sizes = _PAGE_SIZE.findall(info.text)
        if not sizes:
            raise ProgramFailedError(ProgramFailure.ERROR)
        longest = max(*map(float, sizes[-1]), 1)
        resolution = min(_DOTS_PER_INCH, _MAX_SIDE_PIXELS * _POINTS_PER_INCH / longest)
        # Solo lo que se ve al abrirlo, y en gris.
        options = ["-cropbox", "-gray", "-r", f"{resolution:.3f}", *page, "-singlefile"]
        # La extension la pone el programa.
        target = str(image.with_suffix(""))
        command = ["pdftoppm", *options, str(pdf), target]
        run_program(command, _DRAWING_SECONDS, stop_requested)


def _ensure_reachable(pdf: Path) -> None:
    """Si falta el disco, poppler responde lo mismo que con un PDF danado."""
    with pdf.open("rb"):
        pass


def _engine() -> Engine:
    """«pdftotext version 25.03.0», y despues sus autores."""
    answer = run_program([_TEXT_PROGRAM, "-v"], _TEXT_SECONDS, lambda: False)
    return Engine(_TEXT_PROGRAM, answer.messages.split()[2].decode())


def _explain(error: ProgramFailedError) -> Exception:
    if error.cause is ProgramFailure.TIMEOUT:
        # El servidor podia estar ocupado.
        return PreparationFailedError(Obstacle.TOO_COMPLEX, can_retry=True)
    if error.cause is ProgramFailure.MEMORY:
        return PreparationFailedError(Obstacle.TOO_COMPLEX)
    if error.code != _CANNOT_OPEN:
        return error
    is_protected = _NEEDS_PASSWORD in error.message
    return PreparationFailedError(Obstacle.PROTECTED if is_protected else Obstacle.DAMAGED)
