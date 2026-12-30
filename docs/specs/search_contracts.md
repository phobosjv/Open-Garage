# Contratos — `search`

> **Fuente de verdad** (`API-R001`). Añadir es posible; cambiar o quitar, no.

Lo común a toda la API (sesión, cuerpos, errores y paginación) está en
[`identity_contracts.md`](identity_contracts.md). Cómo se interpretan las palabras y en qué orden sale
cada cosa, en [`search_spec.md`](search_spec.md).

## Endpoints HTTP

| Ruta | Quién | Devuelve |
|---|---|---|
| `POST /api/v1/document-searches` | Cualquier sesión | Documentos que ve su taller |
| `POST /api/v1/documents/{document_id}/searches` | Cualquier sesión, si ve el documento | Sus páginas y anotaciones con esas palabras |
| `POST /api/v1/vehicle-searches` | Cualquier sesión, solo su taller | Coches |
| `POST /api/v1/customer-searches` | Cualquier sesión, solo su taller | Clientes |

- Todas son `POST` aunque no guardan nada. Lo que se busca puede ser una matrícula o un nombre, y en la
  dirección quedaría en el historial del navegador (`SEA-R006`). Es lo mismo que ya decidieron
  [`vehicles`](vehicles_contracts.md) y [`customers`](customers_contracts.md).
- Responden 200 con una colección. `limit` y `offset` van en la dirección, como en las demás.
- La pantalla hace las tres a la vez. Si una falla, las otras se muestran igual.

### `POST /api/v1/document-searches`

```json
{
  "text": "par apriete culata",
  "in_text": true,
  "vehicle_id": "e47a90b3-52cd-4e18-9f06-1d7b83c5a2f4",
  "kind": "manual"
}
```

| Campo | Por defecto | Efecto |
|---|---|---|
| `text` | Sin palabras | Lo que se busca. Hasta 200 caracteres y 10 palabras |
| `in_text` | `false` | Con `true`, busca también dentro de los documentos y en las anotaciones del taller |
| `vehicle_id` | | Lo que sirve para ese coche del taller, con su etiqueta |
| `model_id` | | Lo que sirve para ese modelo, con su etiqueta |
| `year` | | Los vinculados a algún modelo que se fabricaba ese año |
| `category_id` | | Los de esa categoría y sus subcategorías |
| `kind` | | Los de ese tipo |
| `own` | `false` | Con `true`, solo los del taller |
| `shared` | `false` | Con `true`, solo los compartidos, propios o no |

Todos son opcionales y se combinan entre sí. Con un identificador que no existe o es de otro taller,
la colección va vacía.

**200**, colección de resultados, con un campo más:

```json
{
  "items": [
    {
      "document": { "id": "0d9c2b1e-5f3a-4b77-8c21-6a4e9f10d352", "...": "..." },
      "fit": "model",
      "match_count": 7,
      "matches": [
        {
          "source": "page",
          "page": 42,
          "fragments": [
            { "text": "…el ", "is_match": false },
            { "text": "par", "is_match": true },
            { "text": " de apriete de la ", "is_match": false },
            { "text": "culata", "is_match": true },
            { "text": " se comprueba en frío…", "is_match": false }
          ]
        }
      ]
    }
  ],
  "total": 1,
  "limit": 50,
  "offset": 0,
  "inside_total": null
}
```

| Campo | Contenido |
|---|---|
| `document` | El documento, igual que en [`documents`](documents_contracts.md) |
| `fit` | `vehicle`, `model`, `other_engine` o `general` (`SEA-R008`). `general` es también la de los de su marca. `null` si no se ha elegido coche ni modelo |
| `match_count` | En cuántas páginas y anotaciones están las palabras. 0 si no se busca dentro |
| `matches` | Las tres mejores, o menos, con las anotaciones delante. Vacío si no se busca dentro o si solo coinciden los datos |
| `matches[].source` | `page` o `annotation` |
| `matches[].page` | La página. `null` en una foto, en un TXT y en una anotación que no la indica |
| `matches[].fragments` | Un trozo del texto, de unos 200 caracteres, partido para poder resaltar las palabras. Texto sin formato: nunca lleva HTML |
| `inside_total` | Cuántos documentos saldrían con `in_text`. Solo si se buscan palabras sin `in_text` y no hay ninguno. Si no, `null` |

Con `vehicle_id` y sin `text`, dentro de cada `fit` van por `issued_on` o, sin ella, por `created_at`,
del más reciente al más antiguo (`SEA-R011`). El orden de lo demás no cambia.

| Código | `error.code` | Cuándo | `details` |
|---|---|---|---|
| 422 | `validation_error` | Un dato no es válido | `fields`: el campo |
| 422 | `validation_error` | Un coche y un modelo a la vez | `fields`: `body.model_id` |

### `POST /api/v1/documents/{document_id}/searches`

```json
{ "text": "par culata" }
```

Dónde están esas palabras dentro de un documento. **200**, colección de coincidencias, con la misma forma
que `matches`: primero las que no tienen página y después por página; en la misma página, la anotación
delante. Dos anotaciones de la misma página salen en el orden en que se escribieron.

- Vale una página que lleve alguna de las palabras y todas las que no estén ya en los datos del documento,
  igual que al buscar con `in_text`. Por eso `total` coincide con el `match_count` de esa búsqueda.
- Las anotaciones son solo las del taller (`SEA-R007`).
- En la papelera no se busca: la colección va vacía (`SEA-R009`).

| Código | `error.code` | Cuándo | `details` |
|---|---|---|---|
| 404 | `not_found` | No ve el documento | |
| 422 | `validation_error` | El texto no es válido o no lleva ninguna palabra | `fields`: `body.text` |

### `POST /api/v1/vehicle-searches`

```json
{ "text": "ibiza rojo" }
```

Los coches del taller, también los archivados, con todas las palabras. **200**, colección de coches,
iguales que en [`vehicles`](vehicles_contracts.md). **422** `validation_error` si el texto no es
válido, con `fields`: `body.text`.

### `POST /api/v1/customer-searches`

```json
{ "text": "paco" }
```

Los clientes del taller con todas las palabras. **200**, colección de clientes, iguales que en
[`customers`](customers_contracts.md). **422** igual que la anterior.

## Tipos compartidos

De `shared/search.py`, que usan los tres contextos:

```python
@dataclass(frozen=True)
class WordForm:
    """Una de las maneras en que puede estar escrita: «5w30», «5w 30»..."""

    text: str
    is_beginning: bool = False  # vale tambien lo que empieza asi


@dataclass(frozen=True)
class SearchWord:
    """Lo escrito, sin sus signos. Un texto la lleva si lleva alguna de sus formas (SEA-R005)."""

    chunks: tuple[str, ...]

    @property
    def key(self) -> str: ...
    @property
    def forms(self) -> Sequence[WordForm]: ...
    def is_in(self, text: str) -> bool: ...
    def is_contained_in(self, text: str) -> bool: ...


def search_words(text: str) -> tuple[SearchWord, ...]:
    """Las palabras que cuentan. ValidationError si no hay ninguna letra ni numero."""


def pattern_of(words: Collection[SearchWord]) -> re.Pattern[str]:
    """La expresion que las encuentra en un texto sin mayusculas ni tildes, para resaltarlas."""
```

`is_in` aplica la tabla de palabras de la especificación, y es lo que usa todo lo que se busca en un
documento fuera del índice: su tipo, su categoría, sus marcas y sus modelos. `is_contained_in` es para coches y
clientes. Solo lo que se ha escrito vale también como principio de otra palabra; el singular o el
plural que se deduce de ello, no: si no, «pares» encontraría «pared».

En `forms` no se repite lo que ya se encuentra: «motor», como principio, incluye «motores».

## Puertos

```python
@dataclass(frozen=True, kw_only=True)
class KnownWord:
    """Una palabra, y lo que nombra fuera de los textos del documento."""

    word: SearchWord
    kinds: Collection[DocumentKind]
    category_ids: Collection[str]
    brand_keys: Collection[str] = ()
    model_ids: Collection[str]
    vehicle_ids: Collection[str]  # solo del taller que busca


@dataclass(frozen=True, kw_only=True)
class ChosenVehicle:
    vehicle_id: str | None  # None si solo se ha elegido un modelo
    model_id: str
    brand_key: str  # la de su modelo, en la forma de compararla (VEH-R006)
    other_engine_ids: Collection[str]


@dataclass(frozen=True, kw_only=True)
class DocumentQuery:
    words: Sequence[KnownWord] = ()
    in_text: bool = False
    chosen: ChosenVehicle | None = None
    filters: DocumentFilters = DocumentFilters()


class DocumentSearch(Protocol):
    """La busqueda de documentos. La cumple un adaptador sobre FTS5."""

    def find(
        self, workshop_id: str, query: DocumentQuery, page: Page
    ) -> PagedResult[FoundDocument]: ...
    def find_inside(
        self, workshop_id: str, document_id: str, words: Sequence[KnownWord], page: Page
    ) -> PagedResult[Match]: ...
    def rebuild_index(self) -> None: ...


class CategoryNames(Protocol):
    """Los nombres de las categorias, vistos desde fuera de `taxonomy`."""

    def named(self, word: SearchWord) -> Collection[str]: ...


class VehicleNames(Protocol):
    """Modelos y coches, vistos desde fuera de `vehicles`."""

    def models_named(self, word: SearchWord) -> Collection[str]: ...
    def units_named(self, workshop_id: str, word: SearchWord) -> Collection[str]: ...
    def models_made_in(self, year: int) -> Collection[str]: ...
    def model_of(self, workshop_id: str, unit_id: str) -> str | None: ...
    def other_engines(self, model_id: str) -> Collection[str] | None: ...
    def brand_of(self, model_id: str) -> str | None: ...
    def brands_named(self, word: SearchWord) -> Collection[str]: ...
```

`DocumentFilters` es el de la lista de documentos, que gana `model_ids`: los vinculados a alguno de esos
modelos. `DocumentRepository` gana `get_many(workshop_id, ids)`, y `DocumentsStore`, `search`,
`category_names` y `vehicle_names`.

`VehicleUnitRepository` gana `search(workshop_id, words, page)`, y `CustomerRepository`, lo mismo. Miran
todos los del taller: son pocos, y así no hay otra copia de esos datos (`DATA-R014`).

| Método | Qué garantiza |
|---|---|
| `find` | Aplica el filtro de `WKS-R006`, el mismo código que usa `DocumentRepository`. Exige el taller |
| `find_inside` | Lo mismo que `find`, en un solo documento y con todas sus coincidencias, no solo tres |
| `rebuild_index` | Vacía y vuelve a crear los tres índices desde lo guardado, aunque estén estropeados (`DATA-R010`) |
| `get_many` | Solo devuelve los que ve ese taller |
| `named` | Las categorías cuyo nombre lleva la palabra, y todas las que cuelgan de ellas |
| `models_named` y `units_named` | Los identificadores de los que llevan la palabra. Los coches, solo de ese taller |
| `model_of` | `None` si el coche no existe o es de otro taller |
| `other_engines` | Los del mismo tipo, marca y nombre, comparados como en `VEH-R006`, con algún año en común. `None` si el modelo no existe |
| `brand_of` | La marca del modelo, en la forma de compararla (`VEH-R006`). `None` si el modelo no existe |
| `brands_named` | Las marcas con algún modelo cuyo nombre lleva la palabra, en la forma de compararlas |

## Esquema de datos

Migración 0011. No cambia ninguna tabla que ya exista: añade tres índices FTS5 y los disparadores que
los mantienen.

| Índice | Columnas | De dónde sale | Se actualiza al |
|---|---|---|---|
| `document_text_index` | `text` | `document_chunk`, por su `id`. No guarda una copia del texto | Guardar, cambiar o borrar una página |
| `document_details_index` | `title`, `description`, `original_name` y, sin indexar, `document_id` | `document` | Subir, corregir o eliminar un documento |
| `annotation_index` | `text` y, sin indexar, `annotation_id` | `annotation` | Escribir, modificar o borrar una anotación |

- Los tres usan `unicode61 remove_diacritics 2`: sin mayúsculas ni tildes. La eñe cuenta como ene,
  igual que en el resto de la aplicación.
- La migración los llena con lo que ya haya.
- Ninguno guarda el taller ni si el documento está compartido. Eso se mira en `document` y en
  `annotation` al buscar, así que no puede quedarse anticuado.
- `original_name` tiene su propia columna para no buscar en ella si el documento es de otro taller.
- `annotation_index` usa `secure-delete`. Los otros no, por lo que tarda (ADR-0020).
- Los disparadores se ejecutan en la misma transacción que el cambio: si algo falla, no queda ni el
  texto ni su índice.

## Orden en el servidor

```
docker compose exec api python -m app.cli rebuild-search-index
```

Vuelve a crear los tres índices. Mientras dura se puede consultar, pero no guardar nada: con 100.000
páginas, algo más de un minuto. Dice cuándo ha terminado, y no muestra ningún dato.

## Registro de acciones

Ninguna acción nueva: buscar no es administrar, y lo que se busca no se guarda (`SEA-R006`).

## Registro del servidor

Nada nuevo. La petición se anota como cualquier otra, sin el cuerpo (`FND-R005`).

## Eventos

Ninguno. Lo que decía la arquitectura inicial, indexar al recibir un evento, lo sustituye ADR-0020.
