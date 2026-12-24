# Contratos — `ingestion`

> **Fuente de verdad** (`API-R001`). Añadir es posible; cambiar o quitar, no.

Lo común a toda la API (sesión, cuerpos y errores) está en
[`identity_contracts.md`](identity_contracts.md). El documento, en
[`documents_contracts.md`](documents_contracts.md), y la cola, en
[`jobs_contracts.md`](jobs_contracts.md).

## Endpoints HTTP

| Ruta | Quién |
|---|---|
| `GET /api/v1/documents/{document_id}/pdf` | Cualquier sesión, si lo ve |
| `POST /api/v1/documents/{document_id}/retries` | Su taller |

Ninguna ruta devuelve el texto entero. La [búsqueda](search_contracts.md) enseña un trozo.

### Campo nuevo del documento: `preparation`

Lo llevan todas las respuestas con un documento, también las listas.

```json
{
  "preparation": {
    "state": "ready",
    "reason": null,
    "has_text": true,
    "is_partial": false,
    "has_pdf": false
  }
}
```

| Campo | Contenido |
|---|---|
| `state` | `pending`, `ready` o `failed` |
| `reason` | Por qué falló el último intento, o `null`. Con `pending`, se volverá a intentar solo |
| `has_text` | Si se ha encontrado algún texto. Puede ser cierto antes de terminar |
| `is_partial` | Si ha terminado y falta texto: alguna página no se pudo leer, se superó un límite o el OCR está desactivado |
| `has_pdf` | Si es un Word o un Excel y ya tiene versión en PDF |

- `pending` incluye lo que se está haciendo en ese momento.
- `reason` es uno de los motivos de [`ingestion_spec.md`](ingestion_spec.md) o de
  [`jobs_spec.md`](jobs_spec.md). Pueden aparecer nuevos: la pantalla debe tener un texto para el
  que no conozca.
- En un documento compartido por otro taller se ve lo mismo.

### `GET /api/v1/documents/{document_id}/pdf`

La versión en PDF de un Word o un Excel. **200** con el fichero, o **206** con la parte que pida la
cabecera `Range`. Las cabeceras son las de `GET …/file`, siempre con `application/pdf` e `inline`.

**404** `not_found` si no ve el documento, si aún no tiene versión en PDF o si no es un Word ni un
Excel: un PDF se ve con `GET …/file`.

### `POST /api/v1/documents/{document_id}/retries`

Devuelve a la cola lo que haya fallado de ese documento, con sus cuatro intentos otra vez, y las
páginas que no se pudieron leer. No recibe nada.

**200**: el documento, ya pendiente. No cambia nada si ya estaba pendiente, o si está listo y no le
falta ninguna página por leer.

| Código | `error.code` | Cuándo |
|---|---|---|
| 403 | `permission_denied` | Lo comparte otro taller |
| 404 | `not_found` | No lo ve |

## Trabajos

| Tipo | Qué hace | Cuándo entra en la cola | Prioridad |
|---|---|---|---|
| `document.prepare` | Convierte si hace falta y guarda el texto que trae cada página | Al subir el documento | 0, la de lo recién subido |
| `document.ocr` | Lee las páginas que se han quedado sin texto | Cuando el anterior encuentra alguna | 2, la última |

- Un documento está `pending` si alguno de sus trabajos está pendiente o en curso; `failed`, si
  alguno ha fallado, y `ready` en los demás casos.
- Con `OCR_ENABLED=false` no se instala quien hace `document.ocr`. Sus trabajos esperan en la cola,
  sin gastar intentos, y no cuentan para el estado del documento.
- `document.prepare` sustituye todo lo que hubiera guardado de ese documento. `document.ocr` solo
  añade.
- Al cabo de dos minutos, `document.ocr` lanza `JobPausedError`: vuelve a la cola sin contar el
  intento y conserva su turno. Cada tanda lee al menos una página.

## Puertos

```python
class TextOrigin(StrEnum):
    NATIVE = "native"
    OCR = "ocr"


class PreparationRepository(Protocol):
    """Lo que se guarda de cada documento."""

    def find(self, document_id: str) -> Document | None: ...
    def results(
        self, workshop_id: str, document_ids: Collection[str]
    ) -> Mapping[str, PreparationResult]: ...
    def replace(self, workshop_id: str, document_id: str, result: PreparedText) -> bool: ...
    def next_unread(self, workshop_id: str, document_id: str) -> int | None: ...
    def save_page(self, workshop_id: str, document_id: str, page: PageText) -> bool: ...
    def forget_unreadable(self, workshop_id: str, document_id: str) -> bool: ...


class PreparationQueue(Protocol):
    """La cola, vista desde fuera de `jobs`."""

    def progress(self, document_ids: Collection[str]) -> Mapping[str, Progress]: ...
    def retry_failed(self, document_id: str, now: datetime) -> None: ...


class DerivedFiles(Protocol):
    """Las versiones en PDF. Se pueden volver a crear (ING-R001)."""

    def save(self, document_id: str, pdf: Path) -> None: ...
    def locate(self, document_id: str) -> Path: ...
    def delete(self, document_id: str) -> None: ...


class PdfReader(Protocol):
    def page_texts(self, pdf: Path, stop_requested: StopRequested) -> PdfTexts: ...
    def draw_page(
        self, pdf: Path, number: int, image: Path, stop_requested: StopRequested
    ) -> None: ...


class PhotoReader(Protocol):
    def straighten(self, photo: Path, image: Path, stop_requested: StopRequested) -> None: ...


class OfficeConverter(Protocol):
    def to_pdf(self, source: Path, pdf: Path, stop_requested: StopRequested) -> None: ...


class OcrPort(Protocol):
    """De `platform/ocr.py`."""

    def extract_text(self, image: Path, stop_requested: StopRequested) -> str: ...
    @property
    def engine(self) -> Engine: ...
```

| Método | Qué garantiza |
|---|---|
| `find` | El único que no pide el taller: el worker no tiene sesión. Ninguna ruta lo usa |
| `results` | Lo que hay guardado, solo de documentos que ve ese taller (`WKS-R006`) |
| `replace` y `save_page` | `False`, sin guardar nada, si el documento ya no existe |
| `next_unread` | La primera página que espera al OCR. `None` si no queda ninguna |
| `forget_unreadable` | Las que no se pudieron leer vuelven a esperar al OCR. `False` si no había ninguna |
| `progress` | Un estado y un motivo por documento, sin contar los tipos de trabajo que no están instalados |
| `DerivedFiles.save` | Sustituye al que hubiera, de una vez: nadie ve uno a medias. Si quedarían menos de 2 GB libres, `storage_full` |
| `DerivedFiles.delete` | No falla si no lo había |
| `page_texts` | Las páginas en su orden, como mucho 5.000, si había más y con qué programa se han leído |
| `draw_page` | Solo lo que se ve de esa página al abrir el PDF |
| `straighten` | Una copia en gris, girada según anotó el móvil, con lo transparente en blanco y 5.000 píxeles por lado como mucho |
| `to_pdf` | Deja un PDF completo o ninguno. No abre nada de lo que enlace el documento |
| `engine` | Falla si Tesseract o alguno de sus idiomas no está. Se consulta antes de cada tanda, para que una mala instalación no dé páginas por leídas |
| `extract_text` | Endereza la imagen y descarta las palabras leídas con una seguridad menor del 60 % |

`PreparationQueue` lo cumple un adaptador de `jobs`. `container.py` los une (`ARCH-R002`).

`DocumentFiles` (E5) gana `read_text`, el principio de un TXT, y `temporary_folder`, una carpeta
fuera del almacén que se borra al terminar.

Lo que pueden lanzar, y a qué lo traduce el worker:

| Error | Cuándo | Qué pasa |
|---|---|---|
| `PreparationFailedError(obstacle, can_retry)` | El fichero está dañado o protegido, o agota la memoria o el tiempo | Falla con ese motivo |
| `StorageFullError` | Quedan menos de 2 GB libres | `storage_full`, y se reintenta |
| `ProgramStoppedError` | El worker tiene que parar | El intento no cuenta |
| `ProgramFailedError(cause)` | Un programa no puede con una página | La página se queda sin texto, y se leen las demás |
| Cualquier otro | Falta un programa, o el disco de los documentos | `unexpected_error`, y se reintenta. Ninguna página se da por leída |

Si el documento se ha eliminado mientras tanto, ninguno es un fallo.

`OcrPort` ya existía en el código, sin que nada lo usara. Cambia para poder parar a mitad y para
llevar los idiomas en su configuración.

## Programas externos

| Programa | Para qué | Tope de tiempo |
|---|---|---|
| `pdftotext` y `pdfinfo` (poppler) | El texto que ya trae un PDF, y si está dañado o protegido | 1 minuto cada uno |
| `pdftoppm` (poppler) | Dibujar una página: en gris, a 300 ppp y con 5.000 píxeles por lado como mucho | 20 segundos |
| `photo_for_ocr.py`, con Pillow | Enderezar y reducir una foto | 20 segundos |
| `office_for_pdf.py`, con Pillow | La copia de un Word o un Excel con la que se crea el PDF | Los 5 minutos de LibreOffice, entre los dos |
| Tesseract | Leer una imagen | 40 segundos. Con los 20 de antes, un minuto por página |
| LibreOffice | Convertir a PDF | 5 minutos |

Todo lo que abre el contenido de un fichero se ejecuta en un proceso aparte, que cumple esto:

- Es el primero que cierra el sistema si falta memoria. El worker sigue en marcha.
- Se cierra, con todo lo que haya lanzado, al llegar a su tope o si el worker tiene que parar.
- No recibe las variables de `.env`: solo la ruta de los programas y una carpeta temporal.
- No puede escribir ficheros de más de 1 GB.
- Trabaja en una carpeta temporal, con un nombre neutro que no dice nada del documento. La carpeta
  se borra al terminar, también si falla.
- No empieza si quedan menos de 2 GB libres: sin sitio, podría dejar el texto a medias sin decirlo.

Un TXT lo lee el propio worker: solo tiene letras.

**Word y Excel.** Antes de convertir se hace una copia en la que las fotos de más de 1.600 píxeles
por lado se reducen a esa medida, y las hojas sin ajuste a página se ponen apaisadas y al ancho de un
A4. El PDF se crea sin etiquetas de accesibilidad: con ellas, el de un Excel de 20.000 filas
ocupa 103 MB en vez de 2.

LibreOffice se abre cada vez con un perfil nuevo que bloquea todo lo que el documento enlace
(`BlockUntrustedRefererLinks`). La versión 26.8, la de la imagen, no abre esos enlaces ni sin el
ajuste. La 24.2 sí incluía en el PDF una imagen del servidor.

## Esquema de datos

| Tabla | Columna | Tipo | Nulo | Notas |
|---|---|---|---|---|
| `document_chunk` | `id` | INTEGER | No | Clave primaria. Un número, porque el índice de búsqueda lo necesita (E8) |
| | `document_id` | TEXT | No | Clave ajena, junto con `workshop_id`, a `document`, con borrado en cascada |
| | `workshop_id` | TEXT | No | El del documento (`WKS-R001`) |
| | `position` | INTEGER | No | Desde 1. En un PDF, un Word o un Excel es la página. Único junto con `document_id` |
| | `text` | TEXT | No | Vacío si no hay nada, o si no se ha leído todavía |
| | `origin` | TEXT | Sí | `native` u `ocr`. Nulo si espera al OCR |
| | `engine`, `engine_version` | TEXT | Sí | `pdftotext`, `tesseract` o, en un TXT, `text`, con la versión de nuestra forma de partirlo. Nulos a la vez que `origin` |
| | `extracted_at` | DATETIME | Sí | UTC. Nulo a la vez que `origin` |
| | `is_readable` | BOOLEAN | No | Falso si el OCR no ha podido con ella. Entonces no hay texto, y el documento sale con `is_partial` |
| `document_preparation` | `document_id` | TEXT | No | Clave primaria. Clave ajena a `document`, con borrado en cascada |
| | `has_text`, `is_partial`, `has_pdf` | BOOLEAN | No | |

- `document` gana un índice único por `id` y `workshop_id`, que necesita la clave ajena doble. Así
  un texto no puede quedar en otro taller, aunque el código fallara.
- El estado y el motivo no se guardan aquí: son los de los trabajos. Con dos copias podrían
  contradecirse.
- `is_partial` de `document_preparation` solo dice si se superó un límite. Lo que falta por una página
  ilegible sale de `document_chunk`: así deja de faltar cuando se consigue leer.
- La versión en PDF está en `derived/ab/<document_id>.pdf`, respecto a `STORAGE_ROOT`. `ab` son las
  dos primeras letras del identificador. La ruta se deduce y no se guarda.

### El fichero y la base de datos

Igual que con los originales, un corte de luz deja como mucho un fichero de más:

- **Al preparar**, primero se guarda el PDF y después se anota. Si el documento ya no existe, se
  borra.
- **Al eliminar el documento**, primero se confirma en la base de datos y después se borra el PDF.

## Configuración

| Variable | Por defecto | Efecto |
|---|---|---|
| `OCR_ENABLED` | `true` | Ya existía. Leer páginas escaneadas y fotos |
| `OCR_LANGS` | `spa+eng` | Ya existía. Los idiomas deben estar en la imagen |
| `WORKER_MEMORY` | `1g` | Nueva. El tope de memoria del worker, que aplica Docker |

## Docker Compose

- `worker` usa su propia imagen: la de la API más LibreOffice y letras equivalentes a las habituales
  de Word y Excel.
- `worker` lleva `mem_limit` y `network_mode: none`. Solo necesita la base de datos y los ficheros,
  que son carpetas del equipo.
- `worker` lleva `init: true`, que recoge los procesos que quedan sueltos al cerrar un programa.
- Las dos imágenes salen del mismo `Dockerfile`: `target: api` y `target: worker`.

## Registro de acciones

Ninguna acción nueva. Reintentar un documento propio es trabajo diario del taller, no administración
(`DATA-R009`).

## Registro del servidor

A los de [`jobs`](jobs_contracts.md) se suma uno:

| Evento | Datos |
|---|---|
| `document_page_unread` | `job_id`, `position` y `cause`: `timeout`, `memory` o `error` |

Nunca el texto, el título, el nombre ni la ruta, tampoco lo que escriban los programas externos en
sus mensajes de error (`DATA-R002`).

## Eventos

| Evento | Cuándo | Datos | Quién lo atiende |
|---|---|---|---|
| `ScannedPagesFound` | Al guardar el texto de un documento con páginas que esperan al OCR, o al reintentar las que no se pudieron leer. En la misma transacción | `document_id` | [`jobs`](jobs_contracts.md), que pone en la cola `document.ocr` |
