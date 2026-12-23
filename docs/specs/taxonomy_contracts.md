# Contratos — `taxonomy`

> **Fuente de verdad** (`API-R001`). Añadir es posible; cambiar o quitar, no.

Lo común a toda la API (sesión, cuerpos, errores y paginación) está en
[`identity_contracts.md`](identity_contracts.md).

## Endpoints HTTP

| Ruta | Quién |
|---|---|
| `GET /api/v1/categories` | Cualquier sesión |
| `POST /api/v1/categories` | `admin` |
| `PATCH /api/v1/categories/{category_id}` | `admin` |
| `DELETE /api/v1/categories/{category_id}` | `admin` |

Con un rol que no figura en la tabla se responde 403 `permission_denied`.

### Objeto común: categoría

```json
{
  "id": "c1f6d0b2-7a54-4f1e-9a37-5b8e2d90c413",
  "name": "Distribución",
  "parent_id": "2b9e4c70-1d83-4a6f-8c25-e07f3a61b9d8",
  "is_system": false
}
```

- `parent_id` es `null` en las principales.
- Con `is_system`, la categoría se puede renombrar, pero no mover ni borrar.
- Las del sistema tienen el mismo `id` en todas las instalaciones, y lo conservan aunque se
  renombren.

### `GET /api/v1/categories`

El árbol, por orden alfabético y con cada categoría seguida de sus subcategorías. **200**,
colección de categorías.

Las páginas seguidas dan el árbol entero en ese mismo orden. El de partida tiene 52: con
`limit=100` llega en una sola petición.

### `POST /api/v1/categories`

Crear una categoría.

```json
{ "name": "Correas", "parent_id": "c1f6d0b2-7a54-4f1e-9a37-5b8e2d90c413" }
```

Sin `parent_id`, o con `null`, es una categoría principal.

**201**: la categoría.

| Código | `error.code` | Cuándo | `details.fields` |
|---|---|---|---|
| 409 | `conflict` | Ya hay una con ese nombre en ese lugar | `body.name` |
| 422 | `validation_error` | Nombre no válido | `body.name` |
| 422 | `validation_error` | La categoría superior no existe o está en el tercer nivel | `body.parent_id` |

### `PATCH /api/v1/categories/{category_id}`

Renombrar, mover o las dos cosas a la vez.

```json
{ "name": "Correas y cadenas", "parent_id": null }
```

Un campo omitido no cambia. En `parent_id`, `null` significa «pasa a ser principal».

**200**: la categoría, también si ya estaba así.

| Código | `error.code` | Cuándo | `details.fields` |
|---|---|---|---|
| 404 | `not_found` | No existe | |
| 409 | `conflict` | Ya hay una con ese nombre en ese lugar | `body.name`, o `body.parent_id` si solo se mueve |
| 409 | `conflict` | Se intenta mover una del sistema | `body.parent_id` |
| 422 | `validation_error` | No se indica ningún cambio | `body` |
| 422 | `validation_error` | Nombre no válido | `body.name` |
| 422 | `validation_error` | El destino no existe, está dentro de ella misma o deja más de tres niveles | `body.parent_id` |

El nombre se comprueba en el destino. Así se puede mover una categoría a un sitio donde el
suyo ya está ocupado, si a la vez se le da otro.

### `DELETE /api/v1/categories/{category_id}`

Borrar una categoría sin subcategorías. Con `?replacement_id=…`, sus documentos pasan antes a la
categoría indicada (`TAX-R002`). **204**, sin decir si había alguno.

| Código | `error.code` | Cuándo | `details.fields` |
|---|---|---|---|
| 404 | `not_found` | No existe | |
| 409 | `conflict` | Es del sistema o tiene subcategorías | |
| 409 | `conflict` | Hay documentos en ella y no se indica otra | `query.replacement_id` |
| 422 | `validation_error` | La sustituta no existe o es la misma | `query.replacement_id` |

## Puertos

```python
class CategoryRepository(Protocol):
    def list_page(self, page: Page) -> PagedResult[Category]: ...
    def list_all(self) -> Sequence[Category]: ...
    def add(self, category: Category) -> None: ...
    def update(self, category: Category) -> None: ...
    def delete(self, category_id: str) -> None: ...


class CategoryDocuments(Protocol):
    """Los documentos de una categoria, vistos desde fuera de `documents`."""

    def move(self, category_id: str, replacement_id: str) -> None: ...


class TaxonomyStore(Protocol):
    """Los repositorios y el registro dentro de una misma transaccion (DATA-R009)."""

    categories: CategoryRepository
    documents: CategoryDocuments
    audit: AuditLog


TaxonomyTransaction = Callable[[], AbstractContextManager[TaxonomyStore]]
```

| Método | Qué garantiza |
|---|---|
| `list_page` | El orden del árbol: cada categoría seguida de sus subcategorías |
| `list_all` | El árbol entero. Solo para modificarlo: la API nunca lo devuelve sin paginar (`API-R004`) |
| `add` y `update` | `ConflictError` si el nombre está ocupado en ese lugar. Lo decide el índice único, aunque el dominio lo haya comprobado antes |
| `update` | Cambia también la ruta de todo lo que cuelga de ella |
| `update` y `delete` | `NotFoundError` si no existe |
| `delete` | `ConflictError` si algo la usa todavía. Lo decide la clave ajena, aunque el dominio lo haya comprobado antes |
| `move` | Pasa los documentos de todos los talleres, también los de las papeleras. No devuelve nada, ni siquiera cuántos |
| `TaxonomyTransaction` | Hay dos: una para escribir y otra solo para leer, que no espera a quien escribe |

Las reglas del árbol se comprueban en el dominio, sin base de datos (`TEST-R003`). Para
modificarlo se lee entero dentro de la transacción: son decenas de filas, y nadie más puede
cambiarlo mientras tanto.

`CategoryDocuments` lo cumple un adaptador de [`documents`](documents_contracts.md). Un adaptador de
este módulo cumple `CategoryBranch`, el puerto con el que `documents` filtra por una categoría y sus
subcategorías. `container.py` los une.

## Esquema de datos

| Tabla | Columna | Tipo | Nulo | Notas |
|---|---|---|---|---|
| `category` | `id` | TEXT | No | Clave primaria, UUID |
| | `parent_id` | TEXT | Sí | Clave ajena a `category`. Índice. Sin valor: es principal |
| | `name` | TEXT | No | Tal como se muestra |
| | `slug` | TEXT | No | El nombre en minúsculas y sin tildes, con `n` en vez de `ñ` y guiones en vez de espacios y signos |
| | `path` | TEXT | No | Único. Los `slug` desde la principal, separados por `/` |
| | `is_system` | BOOLEAN | No | |

Por ejemplo, «Distribución» tiene el `slug` `distribucion` y la ruta `motor/distribucion`.

- La ruta única impide los nombres repetidos en un mismo lugar (`TAX-R004`), y permite buscar
  una categoría con todas sus subcategorías.
- Al renombrar o mover una categoría cambia su ruta y la de todo lo que cuelga de ella, en la
  misma transacción (ADR-0010).
- Ordenar por `path` sin más mezcla ramas, porque `-` va antes que `/`: «Motor eléctrico»
  quedaría entre «Motor» y sus subcategorías. El repositorio lo tiene en cuenta (AC-108).
- La migración crea la tabla y el árbol de partida.
- No hay `workshop_id`: las categorías no son datos de ningún taller (ADR-0012).

## Registro de acciones

| Acción | Cuándo |
|---|---|
| `category.created` | Se crea |
| `category.renamed` | Cambia el nombre |
| `category.moved` | Cambia de lugar |
| `category.deleted` | Se borra |

Se anotan sin `workshop_id`, porque afectan a toda la instalación. Renombrar y mover a la vez
deja dos anotaciones. Lo que no cambia nada no se anota. El árbol de partida tampoco: lo crea
la migración.

## Eventos

Ninguno.
