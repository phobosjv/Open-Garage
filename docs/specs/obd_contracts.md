# Contratos — `obd`

> **Fuente de verdad** (`API-R001`). Añadir es posible; cambiar o quitar, no.

Lo común a toda la API (sesión, cuerpos, errores y paginación) está en
[`identity_contracts.md`](identity_contracts.md). Los límites de cada campo, en
[`obd_spec.md`](obd_spec.md). Los documentos que menciona la ficha se piden con
`POST /api/v1/document-searches`, de [`search`](search_contracts.md).

## Endpoints HTTP

| Ruta | Quién |
|---|---|
| `POST /api/v1/trouble-code-searches` | Cualquier sesión |
| `GET /api/v1/trouble-codes/{code_id}` | Cualquier sesión |
| `POST /api/v1/trouble-codes` | `admin` |
| `PATCH /api/v1/trouble-codes/{code_id}` | `admin` |
| `DELETE /api/v1/trouble-codes/{code_id}` | `admin` |
| `GET /api/v1/trouble-codes/{code_id}/notes` | Cualquier sesión, solo su taller |
| `POST /api/v1/trouble-codes/{code_id}/notes` | Cualquier sesión, solo su taller |
| `PATCH /api/v1/trouble-codes/{code_id}/notes/{note_id}` | Quien la escribió |
| `DELETE /api/v1/trouble-codes/{code_id}/notes/{note_id}` | Quien la escribió, y `owner` y `admin` de su taller |

- Con un rol que no figura en la tabla se responde 403 `permission_denied`, exista o no el código.
- Las notas son siempre del taller de la sesión (`WKS-R002`). Una nota de otro taller responde 404,
  igual que una que no existe (`WKS-R004`).

### Objeto común: código en una lista

```json
{
  "id": "6f1e2d3c-4b5a-4978-8a1b-2c3d4e5f6a7b",
  "code": "P0300",
  "brand": null,
  "also_for": [],
  "title": "Fallo de encendido aleatorio o en varios cilindros"
}
```

`brand` es `null` en los genéricos. `also_for` son las otras marcas para las que vale (`OBD-R009`):
`["Audi", "Cupra", "Seat", "Skoda"]` en los de Volkswagen, `["Citroën"]` en los de Peugeot, y vacía
en los demás.

### Objeto común: código

```json
{
  "id": "6f1e2d3c-4b5a-4978-8a1b-2c3d4e5f6a7b",
  "code": "P0300",
  "brand": null,
  "also_for": [],
  "system": "powertrain",
  "title": "Fallo de encendido aleatorio o en varios cilindros",
  "description": "The engine module detects misfire from crankshaft speed…",
  "description_language": "en",
  "causes": [
    { "text": "Entrada de aire falso (fuga de vacío, ventilación del cárter, junta de admisión)", "likelihood": "high" }
  ],
  "symptoms": ["Testigo de avería encendido o parpadeando"],
  "origin": "obdex",
  "is_machine_translation": true,
  "edited_at": null
}
```

| Campo | Contenido |
|---|---|
| `also_for` | Como en el código de una lista (`OBD-R009`) |
| `system` | `powertrain` (P), `chassis` (C), `body` (B) o `network` (U) |
| `description` | `null` si no tiene |
| `description_language` | `es`, o `en` si aún no está traducida (`OBD-R003`). `null` si no hay descripción |
| `causes[].likelihood` | `high`, `medium`, `low` o `null`. Van de la más a la menos probable |
| `origin` | `obdex`, `manufacturer_list`, `obdb` o `admin` (`OBD-R004`) |
| `is_machine_translation` | Si le queda algún texto traducido que el `admin` no ha corregido |
| `edited_at` | La última vez que lo corrigió el `admin`. `null` si nunca |

Los originales en inglés se guardan, pero no se envían.

### `POST /api/v1/trouble-code-searches`

```json
{ "text": "p03" }
```

`text` es opcional. Cómo se busca y en qué orden salen, en [`obd_spec.md`](obd_spec.md#buscar).

**200**, colección de códigos en una lista, por páginas (`API-R004`).

| Código | `error.code` | Cuándo | `details` |
|---|---|---|---|
| 422 | `validation_error` | Más de 200 caracteres o de 10 palabras | `fields`: `body.text` |

### `GET /api/v1/trouble-codes/{code_id}`

**200**: el código. **404** `not_found` si no existe.

### `POST /api/v1/trouble-codes`

```json
{
  "code": "p1 234",
  "brand": "Seat",
  "title": "Sensor de presión del turbo: señal fuera de rango",
  "description": null,
  "causes": [{ "text": "Sensor averiado", "likelihood": null }],
  "symptoms": []
}
```

`code` y `title` son obligatorios. Los demás se pueden omitir o enviar como `null`; `causes` y
`symptoms` vacíos o `null` quieren decir que no tiene.

**201**: el código, con `origin` `admin`, `is_machine_translation` falso y `edited_at` `null`.

| Código | `error.code` | Cuándo | `details` |
|---|---|---|---|
| 409 | `conflict` | Ya hay uno con ese código y esa marca (`OBD-R002`) | `existing_id`: el que ya existe |
| 422 | `validation_error` | Un dato no es válido | `fields`: el campo |

### `PATCH /api/v1/trouble-codes/{code_id}`

```json
{ "title": "Fallo de encendido en varios cilindros", "causes": [] }
```

Admite `title`, `description`, `causes` y `symptoms`. Uno omitido no cambia; `null` vacía los tres
últimos. `causes` y `symptoms` se sustituyen enteros. `code` y `brand` no se cambian (`OBD-R002`).

Cada texto que llega queda como corregido por el `admin` (`OBD-R005`), también si ya estaba así.
**200**: el código, con `edited_at` puesto.

| Código | `error.code` | Cuándo | `details` |
|---|---|---|---|
| 404 | `not_found` | No existe | |
| 422 | `validation_error` | No se indica ningún cambio, o se envía `code` o `brand` | `fields`: `body` o el campo |
| 422 | `validation_error` | Un dato no es válido | `fields`: el campo |

### `DELETE /api/v1/trouble-codes/{code_id}`

Lo borra para siempre. Las notas de los talleres se quedan (`OBD-R006`). **204**. **404**
`not_found` si no existe.

### Objeto común: nota

```json
{
  "id": "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d",
  "text": "En el Ibiza 6J suele ser la bobina del 3",
  "author": "lola",
  "is_own": true,
  "created_at": "2027-01-02T10:00:00Z",
  "updated_at": null
}
```

`updated_at` es `null` si no se ha modificado. `is_own` dice si la escribió quien pregunta.

### `GET /api/v1/trouble-codes/{code_id}/notes`

Las notas del taller de quien pregunta sobre ese código y esa marca, de la más antigua a la más
reciente. **200**, colección de notas, por páginas. **404** `not_found` si el código no existe.

### `POST /api/v1/trouble-codes/{code_id}/notes`

```json
{ "text": "En el Ibiza 6J suele ser la bobina del 3" }
```

**201**: la nota.

| Código | `error.code` | Cuándo | `details` |
|---|---|---|---|
| 404 | `not_found` | El código no existe | |
| 422 | `validation_error` | El texto no es válido | `fields`: `body.text` |

### `PATCH` y `DELETE /api/v1/trouble-codes/{code_id}/notes/{note_id}`

`PATCH` admite `text`. **200**: la nota. `DELETE` la borra para siempre: **204**.

| Código | `error.code` | Cuándo | `details` |
|---|---|---|---|
| 403 | `permission_denied` | Es de otra persona del taller. El responsable sí puede borrarla | |
| 404 | `not_found` | El código no existe, o la nota no existe, es de otro taller o es de otro código | |
| 422 | `validation_error` | No se indica ningún cambio, o el texto no es válido | `fields`: `body` o `body.text` |

## Puertos

```python
class TroubleCodeRepository(Protocol):
    def search(self, query: CodeQuery, page: Page) -> PagedResult[CodeSummary]: ...
    def get(self, code_id: str) -> TroubleCode | None: ...
    def find(self, key: CodeKey) -> TroubleCode | None: ...
    def add(self, trouble_code: TroubleCode) -> None: ...
    def update(self, trouble_code: TroubleCode) -> None: ...
    def delete(self, code_id: str) -> None: ...


class TroubleCodeNoteRepository(Protocol):
    def list_page(
        self, workshop_id: str, key: CodeKey, page: Page
    ) -> PagedResult[TroubleCodeNote]: ...
    def get(self, workshop_id: str, note_id: str) -> TroubleCodeNote | None: ...
    def add(self, note: TroubleCodeNote) -> None: ...
    def update(self, note: TroubleCodeNote) -> None: ...
    def delete(self, workshop_id: str, note_id: str) -> None: ...


class ObdStore(Protocol):
    """Todo dentro de una misma transaccion (DATA-R009)."""

    codes: TroubleCodeRepository
    notes: TroubleCodeNoteRepository
    audit: AuditLog


ObdTransaction = Callable[[], AbstractContextManager[ObdStore]]
```

| Método | Qué garantiza |
|---|---|
| `CodeKey` | El código y la marca en la forma de compararla (`VEH-R006`). Vacía en los genéricos |
| `search` | Lo de [Buscar](obd_spec.md#buscar), con el texto ya partido en `CodeQuery` |
| `TroubleCodeNoteRepository` | Exige el taller, como argumento o dentro de la nota que se guarda (`WKS-R003`) |
| `update` y `delete` | `NotFoundError` si no existe, o si la nota es de otro taller |
| `ObdTransaction` | Hay dos: una para escribir y otra solo para leer |

El nombre de quien escribió una nota sale de `identity`, como el de las anotaciones.

## Esquema de datos

| Tabla | Columna | Tipo | Nulo | Notas |
|---|---|---|---|---|
| `trouble_code` | `id` | TEXT | No | Clave primaria, UUID |
| | `code` | TEXT | No | En mayúsculas. Único junto con `brand_key` |
| | `brand` | TEXT | Sí | Como se muestra. `null` en los genéricos |
| | `brand_key` | TEXT | No | La marca en la forma de compararla. Vacía en los genéricos |
| | `system` | TEXT | No | `powertrain`, `chassis`, `body` o `network` |
| | `title` | TEXT | No | |
| | `title_en` | TEXT | Sí | El original, si es una traducción |
| | `description` | TEXT | Sí | |
| | `description_en` | TEXT | Sí | El original, esté traducida o no |
| | `causes` | TEXT | No | JSON: lista de `{text, text_en, likelihood}`. `[]` si no tiene |
| | `symptoms` | TEXT | No | JSON: lista de `{text, text_en}`. `[]` si no tiene |
| | `search_key` | TEXT | No | Los dos títulos en minúsculas y sin tildes, para buscar |
| | `origin` | TEXT | No | `obdex`, `manufacturer_list`, `obdb` o `admin` |
| | `translated` | TEXT | No | JSON: los textos que son traducción automática |
| | `edited` | TEXT | No | JSON: los textos que ha corregido el `admin` (`OBD-R005`) |
| | `edited_at` | DATETIME | Sí | UTC |
| | `catalog_version` | TEXT | Sí | La versión del catálogo que escribió sus textos. `null` si lo creó el `admin` |
| `trouble_code_note` | `id` | TEXT | No | Clave primaria, UUID |
| | `workshop_id` | TEXT | No | Clave ajena a `workshop`. Índice junto con `code` y `brand_key` |
| | `code` | TEXT | No | |
| | `brand_key` | TEXT | No | Vacía en los genéricos |
| | `author_id` | TEXT | No | Clave ajena a `account` |
| | `text` | TEXT | No | |
| | `created_at` | DATETIME | No | UTC |
| | `updated_at` | DATETIME | Sí | UTC |

- `trouble_code_note` no tiene clave ajena a `trouble_code`: las notas sobreviven al código
  (`OBD-R006`).
- Los textos traducidos son `title`, `description`, `causes` y `symptoms`. Al corregir uno, el `admin`
  lo quita de `translated` y lo añade a `edited`.
- Una migración crea las tablas y carga el catálogo de partida. Cada tanda de traducción es otra
  migración, que cambia solo los textos que no están en `edited` (`OBD-R005`).

## Registro de acciones

| Acción | Cuándo |
|---|---|
| `trouble_code.created` | El `admin` añade un código |
| `trouble_code.updated` | Lo corrige |
| `trouble_code.deleted` | Lo borra |

Se anota con el código y la marca, que son públicos. Las notas no se anotan: son el trabajo diario de
cada taller (`DATA-R009`).

## Eventos

Ninguno.
