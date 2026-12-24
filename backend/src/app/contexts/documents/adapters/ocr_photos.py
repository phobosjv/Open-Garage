"""Las fotos, antes de pasarlas por el OCR."""

from __future__ import annotations

import sys
from pathlib import Path

from app.contexts.documents.adapters import photo_for_ocr
from app.contexts.documents.domain.preparation import Obstacle, PreparationFailedError
from app.platform.programs import run_program
from app.shared.programs import ProgramFailedError, StopRequested

_SECONDS = 20
# Sin `-I`, sus vecinos de carpeta taparian los modulos de Python que se llamen igual.
_PROGRAM = (sys.executable, "-I", photo_for_ocr.__file__)


class PillowPhotoReader:
    def straighten(self, photo: Path, image: Path, stop_requested: StopRequested) -> None:
        # Si falta el disco, el fallo es ese: la foto no se da por ilegible.
        with photo.open("rb"):
            pass
        try:
            run_program([*_PROGRAM, str(photo), str(image)], _SECONDS, stop_requested)
        except ProgramFailedError as error:
            if error.code == photo_for_ocr.DAMAGED:
                raise PreparationFailedError(Obstacle.DAMAGED) from error
            raise
