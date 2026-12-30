# Contratos — `documents`

> **Fuente de verdad** (`API-R001`). Añadir es posible; cambiar o quitar, no.

Lo común a toda la API (sesión, cuerpos, errores y paginación) está en
[`identity_contracts.md`](identity_contracts.md). Los límites de cada campo, en
[`documents_spec.md`](documents_spec.md). Lo que cambia al borrar una categoría, un modelo o un
coche, en [`taxonomy_contracts.md`](taxonomy_contracts.md) y
[`vehicles_contracts.md`](vehicles_contracts.md).

### Códigos de error nuevos

Se suman a los de `cimientos_contracts.md`.

| `error.code` | HTTP | Cuándo |
|---|---|---|
| `file_too_large` | 413 | El fichero supera el máximo. `details.max_upload_mb` lo indica |
| `storage_full` | 507 | Al guardarlo quedarían menos de 2 GB libres |

## Endpoints HTTP

| Ruta | Quién |
|---|---|
| `GET /api/v1/documents` | Cualquier sesión |
| `POST /api/v1/documents` | Cualquier sesión |
| `GET /api/v1/documents/{document_id}` | Cualquier sesión, si lo ve |
| `GET /api/v1/documents/{document_id}/expiry-notice` | Cualquier sesión, si lo ve |
| `PATCH /api/v1/documents/{document_id}` | Su taller. Si está compartido, también el `admin` |
| `DELETE /api/v1/documents/{document_id}` | `owner` y `admin` de su taller |
| `GET /api/v1/documents/{document_id}/file` | Cualquier sesión, si lo ve |
| `GET /api/v1/documents/{document_id}/pdf` | Cualquier sesión, si lo ve. En [`ingestion`](ingestion_contracts.md) |
| `POST /api/v1/documents/{document_id}/retries` | Su taller. En [`ingestion`](ingestion_contracts.md) |
| `PUT /api/v1/documents/{document_id}/sharing` | `owner` y `admin` de su taller |
| `DELETE /api/v1/documents/{document_id}/sharing` | `owner` y `admin` de su taller |
| `PUT /api/v1/documents/{document_id}/vehicles/{vehicle_id}` | Cualquier sesión, si lo ve |
| `DELETE /api/v1/documents/{document_id}/vehicles/{vehicle_id}` | Cualquier sesión, si lo ve |
| `GET /api/v1/documents/{document_id}/annotations` | Cualquier sesión, si lo ve |
| `POST /api/v1/documents/{document_id}/annotations` | Cualquier sesión, si lo ve |
| `PATCH /api/v1/documents/{document_id}/annotations/{annotation_id}` | Quien la escribió |
| `DELETE /api/v1/documents/{document_id}/annotations/{annotation_id}` | Quien la escribió, y `owner` y `admin` de su taller |
| `POST /api/v1/documents/{document_id}/searches` | Cualquier sesión, si lo ve. En [`search`](search_contracts.md) |
| `GET /api/v1/category-document-counts` | Cualquier sesión |
| `GET /api/v1/expiring-documents` | Cualquier sesión, solo su taller |
| `GET /api/v1/document-settings` | Cualquier sesión |
| `PATCH /api/v1/document-settings` | `admin` |

- **«Si lo ve»**: es de su taller, en cualquier estado, o está compartido (`WKS-R006`). Todo lo
  demás responde 404, igual que si no existiera (`WKS-R004`).
- Primero se comprueba el rol y después el documento. Un `user` que pide eliminar recibe 403,
  exista o no.
- Lo que solo puede hacer su taller, sobre un documento compartido por otro, responde 403.

### Objeto común: documento

```json
{
  "id": "0d9c2b1e-5f3a-4b77-8c21-6a4e9f10d352",
  "title": "Manual de taller, sistema de frenos",
  "kind": "manual",
  "category_id": "c1f6d0b2-7a54-4f1e-9a37-5b8e2d90c413",
  "description": null,
  "issued_on": null,
  "expires_on": null,
  "is_general": false,
  "brands": [],
  "model_ids": ["7e2f4a90-1c3b-4d58-9e06-b2a7c5d81f34"],
  "vehicle_ids": [],
  "file": { "format": "pdf", "size_bytes": 18350080, "original_name": "frenos_v2.pdf" },
  "is_own": true,
  "is_shared": false,
  "is_trashed": false,
  "preparation": {
    "state": "ready", "reason": null, "has_text": true, "is_partial": false, "has_pdf": false
  },
  "created_at": "2026-12-23T10:00:00Z"
}
```

| Campo | Contenido |
|---|---|
| `kind` | `manual`, `diagram` (esquema), `parts` (despiece), `guide` (guía), `datasheet` (ficha técnica), `bulletin` (boletín), `invoice` (factura), `photo` (foto) u `other` (otro). Al buscar cuenta el nombre en español |
| `is_general` | Si sale en todos los coches (`DOC-R002`) |
| `issued_on` | La fecha del documento, `AAAA-MM-DD`, o `null` (`DOC-R017`) |
| `expires_on` | Cuándo caduca o toca la siguiente, `AAAA-MM-DD`, o `null` |
| `brands` | Las marcas, como salen en `GET /api/v1/vehicle-brands`, por orden alfabético |
| `vehicle_ids` | Solo los coches de quien pregunta, también si el documento es de otro taller |
| `file.format` | `pdf`, `jpg`, `png`, `webp`, `txt`, `docx` o `xlsx` |
| `file.original_name` | El nombre que tenía al subirlo. `null` si el documento es de otro taller |
| `is_own` | Si es del taller de quien pregunta. No se dice de qué taller es el resto |
| `preparation` | Cómo va su texto y su versión en PDF. Sus campos, en [`ingestion`](ingestion_contracts.md) |

### `GET /api/v1/documents`

Los documentos que ve quien pregunta, del más reciente al más antiguo. **200**, colección de
documentos.

| Parámetro | Efecto |
|---|---|
| `category_id` | Los de esa categoría y sus subcategorías |
| `kind` | Los de ese tipo |
| `model_id` | Los vinculados a ese modelo |
| `vehicle_id` | Los vinculados a ese coche del taller |
| `own=true` | Solo los del taller |
| `shared=true` | Solo los compartidos, propios o no |
| `trashed=true` | La papelera del taller, en vez de lo demás |

Se combinan entre sí. Con un identificador que no existe o es de otro taller, la colección va
vacía. Para buscar por texto está [`search`](search_contracts.md).

### `POST /api/v1/documents`

Subir un documento. No recibe JSON, sino `multipart/form-data`.

| Campo | Obligatorio | Notas |
|---|---|---|
| `file` | Sí | Uno solo |
| `title`, `kind`, `category_id` | Sí | |
| `description` | No | |
| `issued_on`, `expires_on` | No | `AAAA-MM-DD`, sin hora (`DOC-R017`) |
| `is_general` | No | `true` o `false`. Si no se envía, `false` |
| `brands`, `model_ids`, `vehicle_ids` | No | Se repite el campo para enviar varios. Una marca vale escrita de cualquier forma que se compare igual (`VEH-R006`) |

Hay que enviar `is_general=true`, o alguna marca, modelo o coche (`DOC-R002`).

**201**: el documento, privado.

| Código | `error.code` | Cuándo | `details` |
|---|---|---|---|
| 409 | `conflict` | El fichero ya está en el taller, también en la papelera, o está compartido | `fields`: `body.file`; `existing_id`: ese documento |
| 411 | `validation_error` | La petición no dice cuánto ocupa | |
| 413 | `file_too_large` | Supera el máximo | `max_upload_mb` |
| 422 | `validation_error` | Un dato no es válido, sobra o falta | `fields`: el campo |
| 422 | `validation_error` | El formulario no se puede leer o lleva más de un fichero | `fields`: `body` |
| 422 | `validation_error` | El formato no se admite, lleva macros o está vacío | `fields`: `body.file` |
| 422 | `validation_error` | La categoría, una marca, un modelo o un coche no existe | `fields`: el campo |
| 422 | `validation_error` | No dice para qué coches sirve, o es general y lleva marcas o modelos | `fields`: `body.is_general` |
| 422 | `validation_error` | `expires_on` es anterior a `issued_on` | `fields`: `body.expires_on` |
| 507 | `storage_full` | No queda espacio | |

- **Orden de las comprobaciones.** La sesión, el tamaño anunciado y el espacio se comprueban
  antes de recibir el fichero. El formato, antes de guardarlo en el almacén (`API-R005`). Mientras
  tanto está en una zona temporal, que se vacía sola.
- Si el mismo fichero está en el taller y además lo comparte otro, `existing_id` es el propio.
- Si solo lo tiene otro taller, en privado, la subida sigue adelante sin ningún aviso
  (`DOC-R008`).
- Tras un 409, el documento que ya existe se vincula con `PUT …/vehicles/{vehicle_id}` o con
  `PATCH`.
- nginx admite hasta 1.030 MB solo en esta ruta, y responde 413 sin este formato si se supera. No
  puede leer el máximo que ajusta el `admin`.

### `GET /api/v1/documents/{document_id}`

**200**: el documento. **404** `not_found` si no lo ve.

### `GET /api/v1/documents/{document_id}/expiry-notice`

Si el documento avisa de que caduca (`DOC-R018`, `DOC-R019`). **200**:

```json
{ "notice": "expired" }
```

`notice` es `expired` si ya ha caducado, `soon` si caduca en los próximos 30 días, o `null`. También
es `null` en uno de otro taller, en la papelera, tapado por otro o con todos sus coches archivados.
**404** `not_found` si no lo ve.

### `PATCH /api/v1/documents/{document_id}`

```json
{ "title": "Frenos: manual de taller", "description": null, "model_ids": [] }
```

Admite `title`, `kind`, `category_id`, `description`, `issued_on`, `expires_on`, `is_general`,
`brands`, `model_ids` e `is_trashed`. Uno omitido no cambia. `brands` y `model_ids` sustituyen a la
lista entera. `null` vacía `description`, `issued_on` y `expires_on`, y nada más. Puede quedarse sin
decir para qué coches sirve: lo impide la web, no la API (ver
[`documents_spec.md`](documents_spec.md#para-qué-coches-sirve)). Si llega solo una de las dos
fechas, se compara con la otra que ya tenía.

Con `"is_trashed": true` va a la papelera, y con `false` se recupera.

**200**: el documento, también si ya estaba así.

| Código | `error.code` | Cuándo | `details` |
|---|---|---|---|
| 403 | `permission_denied` | Lo comparte otro taller, y quien lo pide no es `admin` o incluye `is_trashed` | |
| 404 | `not_found` | No lo ve | |
| 409 | `conflict` | Se envía a la papelera uno compartido | `fields`: `body.is_trashed` |
| 422 | `validation_error` | No se indica ningún cambio | `fields`: `body` |
| 422 | `validation_error` | Un dato no es válido, o la categoría, una marca o un modelo no existe | `fields`: el campo |
| 422 | `validation_error` | Queda general y con marcas o modelos | `fields`: `body.is_general` |
| 422 | `validation_error` | `expires_on` queda anterior a `issued_on` | `fields`: `body.expires_on`, o `body.issued_on` si solo se envía esa |

### `DELETE /api/v1/documents/{document_id}`

Elimina para siempre un documento de la papelera, con todas sus anotaciones y vínculos. **204**.
El fichero se borra del disco si ningún otro documento lo usa.

| Código | `error.code` | Cuándo |
|---|---|---|
| 403 | `permission_denied` | Lo pide un `user`, exista o no, o lo comparte otro taller |
| 404 | `not_found` | No lo ve |
| 409 | `conflict` | No está en la papelera |

### `GET /api/v1/documents/{document_id}/file`

**200** con el fichero, o **206** con la parte que pida la cabecera `Range`: un visor puede abrir
un PDF grande sin descargarlo entero. **404** `not_found` si no lo ve.

| Cabecera | Valor |
|---|---|
| `Content-Type` | El del formato guardado, nunca el que dijo quien lo subió |
| `Content-Disposition` | `inline`, o `attachment` en Word y Excel y con `?download=true`. El nombre sale del título |
| `Content-Security-Policy` | `default-src 'none'`. Con `nosniff`, impide ejecutar nada de lo subido (`SEC-R010`) |

Una foto de otro taller se entrega sin la ubicación ni los demás datos del móvil, pero igual y
con el mismo giro (`DOC-R016`). Su tamaño puede no coincidir con `size_bytes`.

### `PUT` y `DELETE /api/v1/documents/{document_id}/sharing`

Compartir y dejar de compartir. Sin cuerpo. **204**, también si ya estaba así.

| Código | `error.code` | Cuándo | `details` |
|---|---|---|---|
| 403 | `permission_denied` | Lo pide un `user`, exista o no, o lo comparte otro taller | |
| 404 | `not_found` | No lo ve | |
| 409 | `conflict` | Se comparte uno que está en la papelera | |
| 409 | `conflict` | Otro taller ya comparte ese fichero | `existing_id`: ese documento |

### `PUT` y `DELETE /api/v1/documents/{document_id}/vehicles/{vehicle_id}`

Vincular el documento a un coche del taller, y desvincularlo. Sin cuerpo. **204**, también si ya
estaba así. El vínculo solo lo ve el taller del coche.

| Código | `error.code` | Cuándo | `details` |
|---|---|---|---|
| 404 | `not_found` | No ve el documento, o el coche no existe o es de otro taller | |
| 422 | `validation_error` | El documento ya está vinculado a 50 coches del taller | `fields`: `path.vehicle_id` |

### Objeto común: anotación

```json
{
  "id": "e8a3f0c4-92d1-4b6e-a5f7-1c0d7b38e629",
  "page": 42,
  "text": "El par correcto es 90 Nm",
  "author": "lola",
  "is_own": true,
  "created_at": "2026-12-23T10:00:00Z",
  "updated_at": null
}
```

`page` es `null` si no se indicó, y `updated_at`, si no se ha modificado. `is_own` dice si la
escribió quien pregunta.

### `GET /api/v1/documents/{document_id}/annotations`

Las anotaciones del taller de quien pregunta: primero las que no tienen página, después por
página, y dentro de cada una, de la más antigua a la más reciente. **200**, colección de
anotaciones. **404** `not_found` si no ve el documento.

### `POST /api/v1/documents/{document_id}/annotations`

```json
{ "text": "El par correcto es 90 Nm", "page": 42 }
```

Solo `text` es obligatorio. **201**: la anotación.

| Código | `error.code` | Cuándo | `details` |
|---|---|---|---|
| 404 | `not_found` | No ve el documento | |
| 422 | `validation_error` | Un dato no es válido | `fields`: el campo |

### `PATCH` y `DELETE /api/v1/documents/{document_id}/annotations/{annotation_id}`

`PATCH` admite los campos del alta. Uno omitido no cambia, y `null` solo vacía `page`. **200**: la
anotación. `DELETE` la borra para siempre: **204**.

| Código | `error.code` | Cuándo | `details` |
|---|---|---|---|
| 403 | `permission_denied` | Es de otra persona del taller. El responsable sí puede borrarla | |
| 404 | `not_found` | No ve el documento, o la anotación no existe, es de otro taller o es de otro documento | |
| 422 | `validation_error` | No se indica ningún cambio | `fields`: `body` |
| 422 | `validation_error` | Un dato no es válido | `fields`: el campo |

### `GET /api/v1/category-document-counts`

Cuántos documentos de cada categoría ve quien pregunta, para explorar. **200**, colección, por
identificador de categoría:

```json
{ "category_id": "c1f6d0b2-7a54-4f1e-9a37-5b8e2d90c413", "total": 12 }
```

- `total` cuenta también los de sus subcategorías. Coincide con el de `GET /api/v1/documents` con ese
  `category_id`.
- Una categoría sin documentos no aparece.
- Admite `own=true` y `shared=true`, con el mismo efecto que en la lista. No cuenta la papelera.
- Aplica el filtro de `WKS-R006`: los documentos privados de otro taller no suman, ni se nota que
  existen.

### `GET /api/v1/expiring-documents`

Lo que avisa en el taller de quien pregunta (`DOC-R018`): del que caduca antes al que caduca después,
y el mismo día, del que se subió antes al que se subió después. **200**, colección de avisos:

```json
{
  "document": { "id": "0d9c2b1e-5f3a-4b77-8c21-6a4e9f10d352", "...": "..." },
  "notice": "expired",
  "vehicles": [{ "id": "e47a90b3-52cd-4e18-9f06-1d7b83c5a2f4", "alias": "Ibiza de Luis" }]
}
```

| Campo | Contenido |
|---|---|
| `document` | El documento |
| `notice` | `expired` si ya ha caducado, o `soon` si caduca en los próximos 30 días |
| `vehicles` | Sus coches activos, por alias. Vacío si no tiene ninguno |

| Parámetro | Efecto |
|---|---|
| `vehicle_id` | Solo los vinculados a ese coche del taller |

- Solo documentos del taller. Tampoco los que comparte otro, aunque el taller los haya vinculado a sus
  coches.
- Sin los de la papelera, los tapados por otro ni los que solo tienen coches archivados (`DOC-R019`).
- Con un coche que no existe, es de otro taller o está archivado, la colección va vacía.
- «Hoy» es el día del reloj de la aplicación en la zona de `TZ`.

### `GET` y `PATCH /api/v1/document-settings`

```json
{ "max_upload_mb": 200 }
```

**200**: los ajustes. Los consulta cualquiera, para que la pantalla avise antes de subir. **422**
`validation_error` si el valor no está entre 1 y 1.024.

## Puertos

```python
class DocumentRepository(Protocol):
    def list_page(
        self, workshop_id: str, filters: DocumentFilters, page: Page
    ) -> PagedResult[Document]: ...
    def get(self, workshop_id: str, document_id: str) -> Document | None: ...
    def get_many(self, workshop_id: str, ids: Collection[str]) -> Mapping[str, Document]: ...  # E8
    def count_by_category(
        self, workshop_id: str, filters: DocumentFilters
    ) -> Mapping[str, int]: ...  # E9. Sin sumar las subcategorias
    def find_same_file(self, workshop_id: str, content_hash: str) -> Document | None: ...
    def find_shared(self, file_id: str) -> str | None: ...
    def add(self, document: Document) -> Document: ...
    def update(self, document: Document) -> None: ...
    def delete(self, workshop_id: str, document_id: str) -> StoredFile | None: ...
    def link_vehicle(self, workshop_id: str, document_id: str, vehicle_id: str) -> None: ...
    def unlink_vehicle(self, workshop_id: str, document_id: str, vehicle_id: str) -> None: ...
    def list_expiring(
        self, workshop_id: str, until: date, active_cars: Collection[str], page: Page,
        vehicle_id: str | None = None,
    ) -> PagedResult[Document]: ...  # E19
    def is_covered(
        self, workshop_id: str, document: Document, active_cars: Collection[str]
    ) -> bool: ...  # E19


class AnnotationRepository(Protocol):
    def list_page(
        self, workshop_id: str, document_id: str, page: Page
    ) -> PagedResult[Annotation]: ...
    def get(self, workshop_id: str, annotation_id: str) -> Annotation | None: ...
    def add(self, annotation: Annotation) -> None: ...
    def update(self, annotation: Annotation) -> None: ...
    def delete(self, workshop_id: str, annotation_id: str) -> None: ...


class SettingsRepository(Protocol):
    def get(self) -> DocumentSettings | None: ...
    def save(self, settings: DocumentSettings) -> None: ...


class DocumentFiles(Protocol):
    """El almacen de ficheros. Fuera de la transaccion: el disco no se puede deshacer."""

    def identify(self, content: BinaryIO, name: str) -> FileFormat: ...
    def save(self, content: BinaryIO, file_format: FileFormat) -> StoredFile: ...
    def locate(self, stored: StoredFile) -> Path: ...
    def read_text(self, stored: StoredFile, max_bytes: int) -> str: ...  # E7
    def without_metadata(self, stored: StoredFile) -> bytes: ...
    def delete(self, stored: StoredFile) -> None: ...
    def free_bytes(self) -> int: ...
    def temporary_folder(self) -> AbstractContextManager[Path]: ...  # E7


class CategoryBranch(Protocol):
    """Una categoria y sus subcategorias, vistas desde fuera de `taxonomy`."""

    def ids(self, category_id: str) -> Sequence[str]: ...
    def parents(self) -> Mapping[str, str | None]: ...  # De quien cuelga cada una


class AuthorNames(Protocol):
    """Como se llama cada cuenta, visto desde fuera de `identity`."""

    def of(self, account_ids: Collection[str]) -> Mapping[str, str]: ...


class VehicleBrands(Protocol):
    """Las marcas que tienen algun modelo, vistas desde fuera de `vehicles` (VEH-R006)."""

    def find(self, names: Collection[str]) -> Mapping[str, tuple[str, str]]: ...


class ActiveCars(Protocol):
    """Los coches de un taller que no estan archivados, vistos desde fuera de `vehicles` (E19)."""

    def aliases(self, workshop_id: str) -> Mapping[str, str]: ...  # Por identificador


class DocumentsStore(Protocol):
    """Todo dentro de una misma transaccion (DATA-R009)."""

    documents: DocumentRepository
    annotations: AnnotationRepository
    settings: SettingsRepository
    search: DocumentSearch  # E8, como los dos siguientes
    category_names: CategoryNames
    vehicle_names: VehicleNames
    brands: VehicleBrands
    cars: ActiveCars  # E19
    branch: CategoryBranch
    authors: AuthorNames
    audit: AuditLog
    events: EventPublisher


DocumentsTransaction = Callable[[], AbstractContextManager[DocumentsStore]]
```

| Método | Qué garantiza |
|---|---|
| Los dos primeros repositorios | Exigen el taller, como argumento o dentro de lo que se guarda (`WKS-R003`) |
| `DocumentRepository.get` y `list_page` | Aplican el filtro de `WKS-R006`, y en `vehicle_ids` solo ponen coches de ese taller |
| `find_same_file` | Solo lo propio o lo compartido, y primero lo propio (`DOC-R008`) |
| `find_shared` | El identificador del documento que ya comparte ese fichero, sea de quien sea. No revela nada: lo compartido lo ve cualquiera |
| `DocumentRepository.add` | Si ya hay un fichero guardado con ese contenido, usa ese y lo devuelve en el documento. El recién subido sobra y se borra |
| `add` y `update` | `ConflictError` si el fichero está repetido. Lo decide un índice único, aunque se haya comprobado antes |
| `add`, `update` y `link_vehicle` | Un error propio si la categoría, el modelo o el coche no existe. Lo decide la clave ajena |
| `DocumentRepository.delete` | Devuelve el fichero solo si ya no lo usa ningún documento |
| `list_expiring` | Los del taller, fuera de la papelera, con `expires_on` hasta `until`, sin tapar, y sin coches o con alguno de `active_cars` (`DOC-R019`). En el orden de la ruta |
| `is_covered` | Si otro documento del taller lo tapa, o si tiene coches y ninguno está en `active_cars` |
| `DocumentsTransaction` | Hay dos: una para escribir y otra solo para leer |
| `identify` | Mira el contenido, y el nombre solo en un `.txt`. `ValidationError` si el formato no se admite, lleva macros o está vacío |
| `save` | Al volver, el fichero está escrito en el disco aunque se vaya la luz. Si falla, no deja nada a medias. En un texto anota su codificación: Unicode (UTF-8 o UTF-16) o la antigua de Windows |
| `without_metadata` | Solo para fotos. Copia lo que hace falta para verla igual (imagen, giro y color) sin volver a comprimirla, y deja fuera todo lo demás, también lo que el móvil pega detrás, como un vídeo. Con una foto dañada no falla |
| `DocumentFiles.delete` | No falla si el fichero ya no estaba |
| `ActiveCars.aliases` | Los coches del taller que no están archivados, con su alias. Devuelve textos, no un `VehicleUnit` (`ARCH-R002`) |
| `VehicleBrands.find` | De cada nombre que exista, la marca como sale en la lista y su forma de compararla (`VEH-R006`). Los que no existen no salen. Devuelve textos, no un `Brand`, porque el adaptador es de `vehicles` (`ARCH-R002`) |

`CategoryBranch` lo cumple un adaptador de `taxonomy`; `AuthorNames`, uno de `identity`, y
`VehicleBrands` y `ActiveCars`, dos de `vehicles`.
`container.py` los une (`ARCH-R002`, `ARCH-R005`). `EventPublisher` es de `shared/events.py`: quien
atiende un evento escribe en esa misma transacción (`ARCH-R010`).

### El fichero y la base de datos

El disco no participa en la transacción, así que el orden evita perder nada:

- **Al subir**, primero se guarda el fichero y después se anota el documento. Si la anotación
  falla, se borra el fichero.
- **Al eliminar**, primero se confirma en la base de datos y después se borra el fichero.
- Un corte de luz entre los dos pasos deja, como mucho, un fichero de más. Nunca un documento sin
  fichero.
- Lo que se sube llega siempre a un fichero con nombre propio, aunque su contenido se repita. Así,
  eliminar un documento mientras otra persona sube el mismo no puede borrar el nuevo.

Dos documentos con el mismo contenido acaban usando un solo fichero (`DOC-R008`).

## Esquema de datos

| Tabla | Columna | Tipo | Nulo | Notas |
|---|---|---|---|---|
| `stored_file` | `id` | TEXT | No | Clave primaria, UUID |
| | `content_hash` | TEXT | No | `sha256`. Único |
| | `relative_path` | TEXT | No | Único. `ab/cd/<sha256>-<id>.pdf`, respecto a `STORAGE_ROOT` (`DATA-R003`) |
| | `format` | TEXT | No | |
| | `media_type` | TEXT | No | Con el juego de caracteres, si es texto |
| | `size_bytes` | INTEGER | No | |
| `document` | `id` | TEXT | No | Clave primaria, UUID |
| | `workshop_id` | TEXT | No | Clave ajena a `workshop`. Único junto con `file_id` |
| | `file_id` | TEXT | No | Clave ajena a `stored_file`. Único entre los compartidos |
| | `original_name` | TEXT | No | Solo para mostrarlo |
| | `title` | TEXT | No | |
| | `kind` | TEXT | No | |
| | `category_id` | TEXT | No | Clave ajena a `category`. Índice |
| | `description` | TEXT | Sí | |
| | `issued_on` | DATE | Sí | `DOC-R017` |
| | `expires_on` | DATE | Sí | No anterior a `issued_on`: lo comprueba la base de datos. Índice junto con `workshop_id` |
| | `is_shared`, `is_trashed` | BOOLEAN | No | No pueden ser ciertos los dos |
| | `is_general` | BOOLEAN | No | Sale en todos los coches (`DOC-R002`) |
| | `created_at` | DATETIME | No | UTC |
| `document_brand` | `document_id`, `brand_key` | TEXT | No | Clave primaria. Clave ajena a `document`. `brand_key`, la marca en la forma de compararla (`VEH-R006`) |
| | `brand` | TEXT | No | Como estaba en la lista al elegirla |
| `document_model` | `document_id`, `model_id` | TEXT | No | Clave primaria. Claves ajenas a `document` y a `vehicle_model` |
| `document_vehicle` | `document_id`, `vehicle_id` | TEXT | No | Clave primaria. Clave ajena a `document` |
| | `workshop_id` | TEXT | No | Clave ajena, junto con `vehicle_id`, a `vehicle_unit` |
| `annotation` | `id` | TEXT | No | Clave primaria, UUID |
| | `document_id` | TEXT | No | Clave ajena a `document`. Índice junto con `workshop_id` |
| | `workshop_id` | TEXT | No | Clave ajena a `workshop` |
| | `author_id` | TEXT | No | Clave ajena a `account` |
| | `page` | INTEGER | Sí | |
| | `text` | TEXT | No | |
| | `created_at` | DATETIME | No | UTC |
| | `updated_at` | DATETIME | Sí | UTC |
| `document_settings` | `id` | INTEGER | No | Clave primaria. Siempre 1: hay una sola fila |
| | `max_upload_mb` | INTEGER | No | De 1 a 1.024 |

- La clave ajena doble de `document_vehicle` impide vincular un coche de otro taller, aunque el
  código fallara.
- `document_brand` no tiene clave ajena: una marca no es una tabla, sino un dato de cada modelo. Si se
  queda sin modelos, sus filas siguen.
- La migración que añade `is_general` lo pone cierto en los documentos sin modelo ni coche de su
  taller.
- La migración que añade `issued_on` y `expires_on` los deja vacíos en todos los documentos.
- Sin fila en `document_settings`, el máximo es `MAX_UPLOAD_MB`.
- Se reparte por `sha256` y no por fecha, como decía ADR-0003: basta para que ninguna carpeta
  acumule miles de ficheros.

## Registro de acciones

| Acción | Cuándo |
|---|---|
| `document.shared` | Se comparte |
| `document.unshared` | Se deja de compartir |
| `document.corrected` | El `admin` corrige uno de otro taller |
| `document.deleted` | Se elimina para siempre |
| `document_settings.changed` | Cambia el tamaño máximo |

Las cuatro primeras se anotan con el taller del documento y su identificador, nunca con su título.
La última, sin taller. Lo que no cambia nada no se anota. Subir, corregir lo propio, usar la
papelera y anotar es el trabajo diario de cada taller, no administración (`DATA-R009`).

## Eventos

| Evento | Cuándo | Datos | Quién lo atiende |
|---|---|---|---|
| `DocumentIngested` | Se sube un documento, en la misma transacción que lo guarda | `document_id` | [`jobs`](jobs_contracts.md), que lo pone en la cola |
| `ScannedPagesFound` | Al prepararlo quedan páginas para el OCR. En [`ingestion`](ingestion_contracts.md) | `document_id` | [`jobs`](jobs_contracts.md), que lo pone en la cola |
