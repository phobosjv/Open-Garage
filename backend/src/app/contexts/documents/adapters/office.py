"""Los Word y Excel, convertidos a PDF con LibreOffice (ADR-0018)."""

from __future__ import annotations

import shutil
import sys
import time
from pathlib import Path

from app.contexts.documents.adapters import office_for_pdf
from app.contexts.documents.domain.preparation import Obstacle, PreparationFailedError
from app.platform.programs import run_program, temporary_folder
from app.shared.programs import ProgramFailedError, ProgramFailure, StopRequested

# Tres veces mas que lo mas lento que se ha medido (ADR-0019).
_SECONDS = 300
# Sin `-I`, sus vecinos de carpeta taparian los modulos de Python que se llamen igual.
_COPIER = (sys.executable, "-I", office_for_pdf.__file__)
_LIBREOFFICE = ("soffice", "--headless", "--norestore")
_EXPORTERS = {".docx": "writer_pdf_Export", ".xlsx": "calc_pdf_Export"}
# Con etiquetas de accesibilidad, el de un Excel grande ocupa cincuenta veces mas.
_OPTIONS = '{"UseTaggedPDF":{"type":"boolean","value":"false"}}'
_CANNOT_LOAD = "source file could not be loaded"
# Que no abra nada que el documento enlace. Las versiones antiguas incluian en el PDF cualquier
# imagen del servidor.
_SETTINGS = """<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry">
<item oor:path="/org.openoffice.Office.Common/Security/Scripting">
<prop oor:name="BlockUntrustedRefererLinks" oor:op="fuse"><value>true</value></prop>
</item>
</oor:items>
"""


class LibreOfficeConverter:
    def to_pdf(self, source: Path, pdf: Path, stop_requested: StopRequested) -> None:
        # Si falta el disco, el fallo es ese: el documento no se da por danado.
        with source.open("rb"):
            pass
        ends_at = time.monotonic() + _SECONDS
        with temporary_folder() as folder:
            copy = folder / f"document{source.suffix}"
            convert = _prepare_conversion(copy)
            try:
                run_program([*_COPIER, str(source), str(copy)], _SECONDS, stop_requested)
                left = round(ends_at - time.monotonic())
                messages = run_program(convert, left, stop_requested).messages
            except ProgramFailedError as error:
                raise _explain(error) from None
            # Las versiones antiguas lo avisan, pero terminan como si hubiera ido bien.
            if _CANNOT_LOAD.encode() in messages:
                raise PreparationFailedError(Obstacle.DAMAGED)
            # El nombre lo pone el programa, a partir del de la copia.
            shutil.move(copy.with_suffix(".pdf"), pdf)


def _prepare_conversion(copy: Path) -> list[str]:
    """La orden, y al lado de la copia, los ajustes con los que se ejecuta."""
    profile = copy.with_name("profile")
    settings = profile / "user" / "registrymodifications.xcu"
    settings.parent.mkdir(parents=True)
    settings.write_text(_SETTINGS, encoding="utf-8")
    return [
        *_LIBREOFFICE,
        f"-env:UserInstallation={profile.as_uri()}",
        "--convert-to",
        f"pdf:{_EXPORTERS[copy.suffix]}:{_OPTIONS}",
        "--outdir",
        str(copy.parent),
        str(copy),
    ]


def _explain(error: ProgramFailedError) -> Exception:
    if error.cause is ProgramFailure.TIMEOUT:
        # El servidor podia estar ocupado.
        return PreparationFailedError(Obstacle.TOO_COMPLEX, can_retry=True)
    if error.cause is ProgramFailure.MEMORY:
        return PreparationFailedError(Obstacle.TOO_COMPLEX)
    if error.code == office_for_pdf.DAMAGED or _CANNOT_LOAD in error.message:
        return PreparationFailedError(Obstacle.DAMAGED)
    return error
