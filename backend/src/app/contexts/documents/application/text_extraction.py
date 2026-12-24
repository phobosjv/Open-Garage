"""Sacar el texto de los documentos. Lo hace el worker, sin sesion ni prisa (ARCH-R009).

Mientras se lee un fichero no hay ninguna transaccion abierta (PERS-R002). El taller sale del
propio documento, y se usa en todo lo que se guarda.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import timedelta
from pathlib import Path

from app.contexts.documents.domain.document import Document, FileFormat
from app.contexts.documents.domain.events import ScannedPagesFound
from app.contexts.documents.domain.preparation import (
    MAX_TEXT_BYTES,
    PageText,
    PreparedText,
    TextOrigin,
    TextSource,
)
from app.contexts.documents.ports.files import DocumentFiles
from app.contexts.documents.ports.preparation import (
    DerivedFiles,
    OfficeConverter,
    PdfReader,
    PhotoReader,
)
from app.contexts.documents.ports.repositories import DocumentsTransaction
from app.platform.logging import get_logger
from app.platform.ocr import OcrPort
from app.shared.clock import Clock
from app.shared.programs import Engine, ProgramFailedError, StopRequested

# Entre una y otra pasa lo que este esperando (ING-R003).
_READING_TURN = timedelta(minutes=2)
# Un TXT no lo lee ningun programa. Cambia si cambia la forma de partirlo.
_PLAIN_TEXT = Engine("text", "1")


@dataclass(frozen=True, kw_only=True)
class FileReaders:
    """Donde estan los ficheros, y lo que los abre."""

    files: DocumentFiles
    derived: DerivedFiles
    pdf: PdfReader
    photos: PhotoReader
    office: OfficeConverter

    def locate_pdf(self, document: Document) -> Path:
        """El que se subio o, en un Word o un Excel, el que se ha creado."""
        if document.file.format.is_office:
            return self.derived.locate(document.id)
        return self.files.locate(document.file)


class TextExtraction:
    """El texto que ya trae cada pagina."""

    def __init__(
        self,
        write: DocumentsTransaction,
        read: DocumentsTransaction,
        readers: FileReaders,
        clock: Clock,
    ) -> None:
        self._write = write
        self._read = read
        self._readers = readers
        self._clock = clock

    def run(self, document_id: str, stop_requested: StopRequested) -> bool:
        """Siempre termina: cierto. Hacerlo dos veces deja lo mismo que hacerlo una."""
        document = _find(self._read, document_id)
        if document is None:
            return True
        result = self._extract(document, stop_requested)
        with self._write() as store:
            saved = store.preparations.replace(document.workshop_id, document_id, result)
            if saved and result.has_unread_pages:
                found = ScannedPagesFound(document_id=document_id, occurred_at=self._clock())
                store.events.publish(found)
        if result.has_pdf and not saved:
            # Lo han eliminado mientras se convertia: ya nadie mas borraria su PDF.
            self._readers.derived.delete(document_id)
        return True

    def _extract(self, document: Document, stop_requested: StopRequested) -> PreparedText:
        file = document.file
        if file.format.is_photo:
            return PreparedText.of_photo()
        if file.format is FileFormat.TXT:
            text = self._readers.files.read_text(file, MAX_TEXT_BYTES)
            is_partial = file.size_bytes > MAX_TEXT_BYTES
            return PreparedText.of_text(text, self._native(_PLAIN_TEXT), is_partial=is_partial)
        if file.format.is_office:
            return self._convert(document, stop_requested)
        return self._read_pdf(self._readers.files.locate(file), stop_requested)

    def _convert(self, document: Document, stop_requested: StopRequested) -> PreparedText:
        """Su texto es el de su version en PDF, que se guarda para verlo."""
        readers = self._readers
        with readers.files.temporary_folder() as folder:
            pdf = folder / "document.pdf"
            readers.office.to_pdf(readers.files.locate(document.file), pdf, stop_requested)
            result = self._read_pdf(pdf, stop_requested)
            readers.derived.save(document.id, pdf)
        return replace(result, has_pdf=True)

    def _read_pdf(self, pdf: Path, stop_requested: StopRequested) -> PreparedText:
        found = self._readers.pdf.page_texts(pdf, stop_requested)
        source = self._native(found.engine)
        return PreparedText.of_pages(found.texts, source, is_partial=found.has_more)

    def _native(self, engine: Engine) -> TextSource:
        return TextSource(TextOrigin.NATIVE, engine, self._clock())


class ScannedPages:
    """Las paginas sin texto aprovechable y las fotos, con OCR."""

    def __init__(
        self,
        write: DocumentsTransaction,
        read: DocumentsTransaction,
        readers: FileReaders,
        ocr: OcrPort,
        clock: Clock,
    ) -> None:
        self._write = write
        self._read = read
        self._readers = readers
        self._ocr = ocr
        self._clock = clock
        self._log = get_logger("documents")

    def run(self, document_id: str, stop_requested: StopRequested) -> bool:
        """Una tanda, de una pagina por lo menos. Falso si quedan mas.

        Cada pagina se guarda al leerla: un corte no obliga a repetirla (ING-R004).
        """
        engine = self._ocr.engine
        ends_at = self._clock() + _READING_TURN
        while True:
            document = _find(self._read, document_id)
            position = None if document is None else self._next_unread(document)
            if document is None or position is None:
                return True
            page = self._read_page(document, position, engine, stop_requested)
            with self._write() as store:
                store.preparations.save_page(document.workshop_id, document_id, page)
            if self._clock() >= ends_at:
                return self._next_unread(document) is None

    def _next_unread(self, document: Document) -> int | None:
        with self._read() as store:
            return store.preparations.next_unread(document.workshop_id, document.id)

    def _read_page(
        self, document: Document, position: int, engine: Engine, stop_requested: StopRequested
    ) -> PageText:
        """Una imposible no impide leer las demas (ING-R006)."""
        text, is_readable = "", True
        try:
            text = self._recognize(document, position, stop_requested)
        except ProgramFailedError as error:
            # El worker le anade el trabajo. Nada del documento (DATA-R002).
            self._log.warning("document_page_unread", position=position, cause=error.cause)
            is_readable = False
        source = TextSource(TextOrigin.OCR, engine, self._clock())
        return PageText(position=position, text=text, source=source, is_readable=is_readable)

    def _recognize(self, document: Document, position: int, stop_requested: StopRequested) -> str:
        readers = self._readers
        with readers.files.temporary_folder() as folder:
            image = folder / "page.pgm"
            if document.file.format.is_photo:
                photo = readers.files.locate(document.file)
                readers.photos.straighten(photo, image, stop_requested)
            else:
                pdf = readers.locate_pdf(document)
                readers.pdf.draw_page(pdf, position, image, stop_requested)
            return self._ocr.extract_text(image, stop_requested)


def _find(read: DocumentsTransaction, document_id: str) -> Document | None:
    """None si se ha eliminado mientras esperaba."""
    with read() as store:
        return store.preparations.find(document_id)
