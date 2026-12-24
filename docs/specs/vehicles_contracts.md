# Contratos — `vehicles`

> **Fuente de verdad** (`API-R001`). Añadir es posible; cambiar o quitar, no.

Lo común a toda la API (sesión, cuerpos, errores y paginación) está en
[`identity_contracts.md`](identity_contracts.md). Los límites de cada campo, en
[`vehicles_spec.md`](vehicles_spec.md).

## Endpoints HTTP

| Ruta | Quién |
|---|---|
| `GET /api/v1/vehicle-brands` | Cualquier sesión |
| `GET /api/v1/vehicle-models` | Cualquier sesión |
| `POST /api/v1/vehicle-models` | Cualquier sesión |
| `GET /api/v1/vehicle-models/{model_id}` | Cualquier sesión |
| `PATCH /api/v1/vehicle-models/{model_id}` | `admin` |
| `DELETE /api/v1/vehicle-models/{model_id}` | `admin` |
| `GET /api/v1/vehicles` | Cualquier sesión, solo su taller |
| `POST /api/v1/vehicles` | Cualquier sesión, solo su taller |
| `GET /api/v1/vehicles/{vehicle_id}` | Cualquier sesión, solo su taller |
| `PATCH /api/v1/vehicles/{vehicle_id}` | Cualquier sesión, solo su taller |
| `DELETE /api/v1/vehicles/{vehicle_id}` | `owner` y `admin`, solo su taller |
| `GET /api/v1/vehicles/{vehicle_id}/photo` | Cualquier sesión, solo su taller |
| `PUT /api/v1/vehicles/{vehicle_id}/photo` | Cualquier sesión, solo su taller |
| `DELETE /api/v1/vehicles/{vehicle_id}/photo` | Cualquier sesión, solo su taller |
| `POST /api/v1/vehicle-searches` | Cualquier sesión, solo su taller. En [`search`](search_contracts.md) |

- Con un rol que no figura en la tabla se responde 403 `permission_denied`.
- El taller sale siempre de la sesión (`WKS-R002`). Un coche de otro taller responde 404, igual
  que uno que no existe (`WKS-R004`).
- Un coche se archiva con `PATCH`. `DELETE` elimina para siempre uno ya archivado (`VEH-R008`).

### Objetos comunes

**Modelo**

```json
{
  "id": "8d2f7c1e-3b60-4a95-b1c8-6e0a4f9d2753",
  "kind": "car",
  "brand": "SEAT",
  "name": "Ibiza",
  "year_from": 1999,
  "year_to": 2002,
  "fuel": "diesel",
  "displacement_cc": 1896,
  "power_cv": 90,
  "engine_code": null
}
```

| Campo | Valores |
|---|---|
| `kind` | `car`, `motorcycle`, `van` |
| `fuel` | `petrol`, `diesel`, `hybrid`, `electric`, `other` |
| `year_to`, `displacement_cc`, `power_cv`, `engine_code` | `null` si no se conocen o no se aplican |

**Coche**

```json
{
  "id": "e47a90b3-52cd-4e18-9f06-1d7b83c5a2f4",
  "alias": "Ibiza rojo",
  "model": { "id": "8d2f7c1e-3b60-4a95-b1c8-6e0a4f9d2753", "...": "..." },
  "plate": "0000BBB",
  "vin": null,
  "year": 2001,
  "mileage_km": 214000,
  "color": "Rojo",
  "notes": null,
  "customer_id": null,
  "photo_url": "/api/v1/vehicles/e47a90b3-52cd-4e18-9f06-1d7b83c5a2f4/photo?v=5c0e9a17",
  "is_archived": false,
  "created_at": "2026-12-22T10:00:00Z"
}
```

`model` es el modelo completo, para mostrar una lista sin más peticiones. No lleva el taller. Del
cliente va solo el identificador, porque su ficha es de [`customers`](customers_contracts.md).

`photo_url` es la dirección de la foto de portada, lista para mostrarla, o `null` si no tiene. Cambia
cada vez que cambia la foto. No se envía al crear ni al modificar un coche.

### `GET /api/v1/vehicle-brands`

Las marcas que tienen algún modelo, por orden alfabético. **200**, colección de
`{ "name": "SEAT" }`.

### `GET /api/v1/vehicle-models`

Por marca, nombre y primer año. **200**, colección de modelos.

| Parámetro | Efecto |
|---|---|
| `brand` | Solo esa marca, comparada como en `VEH-R006` |
| `kind` | Solo ese tipo |
| `q` | Hasta 100 caracteres. Cada palabra debe aparecer en la marca, el nombre o el código de motor, sin distinguir mayúsculas, tildes ni signos |

Se combinan entre sí. Sin resultados, la colección va vacía.

### `POST /api/v1/vehicle-models`

```json
{
  "kind": "car",
  "brand": "seat",
  "name": "Ibiza",
  "year_from": 1999,
  "year_to": 2002,
  "fuel": "diesel",
  "displacement_cc": 1896,
  "power_cv": 90
}
```

`year_to`, `displacement_cc`, `power_cv` y `engine_code` se pueden omitir o enviar como `null`.
Si la marca ya existe, se usa como ya estaba escrita: aquí, «SEAT».

**201**: el modelo.

| Código | `error.code` | Cuándo | `details` |
|---|---|---|---|
| 409 | `conflict` | Ya existe uno igual | `existing_id`: el que ya existe |
| 422 | `validation_error` | Un dato no es válido | `fields`: el campo |
| 422 | `validation_error` | Falta la motorización | `fields`: los que faltan de `body.displacement_cc` y `body.power_cv` |

### `GET /api/v1/vehicle-models/{model_id}`

**200**: el modelo. **404** `not_found` si no existe.

### `PATCH /api/v1/vehicle-models/{model_id}`

Admite los mismos campos que el alta. Uno omitido no cambia. `null` vacía los cuatro que lo
admiten. El resultado tiene que ser un modelo válido.

Escribir de otra forma la marca que ya tiene, como «Seat» por «SEAT», la cambia en todos sus
modelos. Si se indica otra marca que ya existe, se usa como estaba escrita.

**200**: el modelo, también si ya estaba así.

| Código | `error.code` | Cuándo | `details` |
|---|---|---|---|
| 404 | `not_found` | No existe | |
| 409 | `conflict` | Queda igual que otro | `existing_id` |
| 422 | `validation_error` | No se indica ningún cambio | `fields`: `body` |
| 422 | `validation_error` | Un dato no es válido o falta la motorización | `fields` |

### `DELETE /api/v1/vehicle-models/{model_id}`

Con `?replacement_id=…`, sus coches pasan antes al modelo indicado, también los archivados, y lo
mismo sus documentos. **204**, sin decir si había alguno.

| Código | `error.code` | Cuándo | `details.fields` |
|---|---|---|---|
| 404 | `not_found` | No existe | |
| 409 | `conflict` | Hay coches o documentos que lo usan y no se indica otro | `query.replacement_id` |
| 422 | `validation_error` | El sustituto no existe o es el mismo modelo | `query.replacement_id` |

### `GET /api/v1/vehicles`

Los coches del taller, por alias. **200**, colección de coches.

| Parámetro | Efecto |
|---|---|
| `archived` | `false` por defecto: solo los activos. Con `true`, solo los archivados |
| `model_id` | Solo los de ese modelo |
| `customer_id` | Solo los de ese cliente. Si es de otro taller, ninguno |

No se busca por matrícula ni por VIN en la dirección: quedaría en el historial del navegador. Para eso
está `POST /api/v1/vehicle-searches`.

### `POST /api/v1/vehicles`

```json
{
  "alias": "Ibiza rojo",
  "model_id": "8d2f7c1e-3b60-4a95-b1c8-6e0a4f9d2753",
  "plate": "0000-bbb",
  "mileage_km": 214000
}
```

Solo `alias` y `model_id` son obligatorios. Los demás se pueden omitir o enviar como `null`.

**201**: el coche.

| Código | `error.code` | Cuándo | `details` |
|---|---|---|---|
| 409 | `conflict` | Otro coche del taller tiene ese VIN | `fields`: `body.vin`; `existing_id`: ese coche |
| 422 | `validation_error` | Un dato no es válido | `fields` |
| 422 | `validation_error` | El modelo no existe | `fields`: `body.model_id` |
| 422 | `validation_error` | El cliente no existe o es de otro taller | `fields`: `body.customer_id` |

Si el VIN está en otro taller, el alta sigue adelante sin ningún aviso.

### `GET /api/v1/vehicles/{vehicle_id}`

**200**: el coche, también si está archivado. **404** `not_found` si no existe o es de otro taller.

### `PATCH /api/v1/vehicles/{vehicle_id}`

```json
{ "mileage_km": 215300, "is_archived": true }
```

Admite los campos del alta e `is_archived`. Uno omitido no cambia, y `null` vacía los
opcionales. `alias`, `model_id` e `is_archived` no admiten `null`. Un coche archivado también se
puede modificar.

**200**: el coche, también si ya estaba así. Los errores son los del alta, más 404 `not_found` y
422 si no se indica ningún cambio (`fields`: `body`).

### `DELETE /api/v1/vehicles/{vehicle_id}`

Elimina para siempre un coche archivado. **204**. Su VIN vuelve a quedar libre, y los documentos
privados que solo eran suyos van a la papelera (`DOC-R013`). Su foto de portada se borra.

| Código | `error.code` | Cuándo |
|---|---|---|
| 403 | `permission_denied` | Lo pide un `user`, exista o no el coche |
| 404 | `not_found` | No existe o es de otro taller |
| 409 | `conflict` | No está archivado |

### `GET /api/v1/vehicles/{vehicle_id}/photo`

**200** con la foto. **404** `not_found` si el coche no tiene, no existe o es de otro taller.

| Cabecera | Valor |
|---|---|
| `Content-Type` | `image/jpeg`, siempre |
| `Content-Disposition` | `inline`, sin nombre |
| `Content-Security-Policy` | `default-src 'none'` (`SEC-R010`) |
| `Cache-Control` | `private, max-age=31536000, immutable`. El navegador no la vuelve a pedir |

Se pide con la dirección de `photo_url`. `v` no la comprueba nadie: solo hace que una foto nueva
tenga otra dirección, y el navegador no muestre la antigua.

### `PUT /api/v1/vehicles/{vehicle_id}/photo`

Pone la foto de portada, o sustituye a la que hay. El cuerpo es la propia imagen, con
`Content-Type: image/jpeg`. No es un formulario ni JSON.

**200**: el coche, con su `photo_url` nueva.

| Código | `error.code` | Cuándo | `details` |
|---|---|---|---|
| 404 | `not_found` | El coche no existe o es de otro taller | |
| 413 | `file_too_large` | Pasa de 1 MB | `max_upload_mb`: 1 |
| 422 | `validation_error` | No es un JPG que se pueda abrir, es demasiado grande o no es 4:3 | `fields`: `body` |
| 507 | `storage_full` | No queda espacio | |

- La sesión y el coche se comprueban antes de abrir la imagen.
- nginx responde 413 sin este formato si se pasa de 1 MB, como en las demás rutas.
- Si falla, el coche conserva la foto que tenía.

### `DELETE /api/v1/vehicles/{vehicle_id}/photo`

Quita la foto y la borra para siempre. Sin cuerpo. **204**, también si no tenía. **404** `not_found`
si el coche no existe o es de otro taller.

## Puertos

```python
class VehicleModelRepository(Protocol):
    def list_page(self, filters: ModelFilters, page: Page) -> PagedResult[VehicleModel]: ...
    def list_brands(self, page: Page) -> PagedResult[str]: ...
    def get(self, model_id: str) -> VehicleModel | None: ...
    def find_same(self, model: VehicleModel) -> VehicleModel | None: ...
    def find_brand(self, brand: str) -> str | None: ...
    def add(self, model: VehicleModel) -> None: ...
    def update(self, model: VehicleModel) -> None: ...
    def rename_brand(self, brand: str) -> None: ...
    def delete(self, model_id: str) -> None: ...


class VehicleUnitRepository(Protocol):
    def list_page(
        self, workshop_id: str, filters: UnitFilters, page: Page
    ) -> PagedResult[VehicleUnit]: ...
    def search(
        self, workshop_id: str, words: Collection[SearchWord], page: Page
    ) -> PagedResult[VehicleUnit]: ...  # E8
    def get(self, workshop_id: str, unit_id: str) -> VehicleUnit | None: ...
    def find_by_vin(self, workshop_id: str, vin: str) -> VehicleUnit | None: ...
    def add(self, unit: VehicleUnit) -> None: ...
    def update(self, unit: VehicleUnit) -> None: ...
    def delete(self, workshop_id: str, unit_id: str) -> None: ...


class ModelReplacement(Protocol):
    """Cambia el modelo de los coches de todos los talleres, sin mostrar ninguno."""

    def replace_model(self, model_id: str, replacement_id: str) -> None: ...


class VehicleDocuments(Protocol):
    """Los documentos vinculados a modelos y coches, vistos desde fuera de `documents`."""

    def replace_model(self, model_id: str, replacement_id: str) -> None: ...
    def release_unit(self, workshop_id: str, unit_id: str) -> None: ...


class VehiclePhotos(Protocol):
    """Las fotos de portada en el disco. Fuera de la transaccion: el disco no se puede deshacer."""

    def save(self, content: bytes) -> str: ...
    def locate(self, relative_path: str) -> Path: ...
    def delete(self, relative_path: str) -> None: ...
    def free_bytes(self) -> int: ...


class VehiclesStore(Protocol):
    """Los repositorios y el registro dentro de una misma transaccion (DATA-R009)."""

    models: VehicleModelRepository
    units: VehicleUnitRepository
    replacement: ModelReplacement
    documents: VehicleDocuments
    audit: AuditLog


VehiclesTransaction = Callable[[], AbstractContextManager[VehiclesStore]]
```

| Método | Qué garantiza |
|---|---|
| `find_same`, `find_brand` y `rename_brand` | Comparan como en `VEH-R006` |
| `add` y `update` de modelos | `ConflictError` si ya hay uno igual. Lo decide el índice único |
| `delete` de modelos | `ConflictError` si algún coche o documento lo usa. Lo decide la clave ajena |
| `VehicleUnitRepository` | Exige el taller, como argumento o dentro del coche que se guarda (`WKS-R003`) |
| `add` y `update` de coches | `ConflictError` si el VIN está ocupado en el taller, y `ValidationError` si el modelo no existe, o si el cliente no existe o es de otro taller |
| `update`, y `delete` de coches | `NotFoundError` si no existe. En un coche, también si es de otro taller |
| `replace_model` | Solo estas dos operaciones cambian coches y documentos de varios talleres. No devuelven nada, ni siquiera cuántos han cambiado |
| `release_unit` | Desvincula el coche de todos sus documentos. Los privados del taller que se quedan sin ningún otro coche suyo ni modelo van a la papelera |
| `VehiclePhotos.save` | Comprueba la imagen y guarda en el almacén una nueva, reducida y sin sus datos (`VEH-R010`). Devuelve su ruta relativa (`DATA-R003`). `ValidationError` si no se admite, y entonces no deja nada en el disco |
| `VehiclePhotos.delete` | No falla si ya no está |
| `VehiclesTransaction` | Hay dos: una para escribir y otra solo para leer |

Un adaptador de este módulo cumple también `CustomerVehicles`, el puerto de
[`customers`](customers_contracts.md) que suelta los coches de un cliente al borrarlo. A
`VehicleDocuments` lo cumple uno de [`documents`](documents_contracts.md).

## Esquema de datos

| Tabla | Columna | Tipo | Nulo | Notas |
|---|---|---|---|---|
| `vehicle_model` | `id` | TEXT | No | Clave primaria, UUID |
| | `kind` | TEXT | No | |
| | `brand` | TEXT | No | Tal como se muestra |
| | `name` | TEXT | No | Tal como se muestra |
| | `year_from` | INTEGER | No | |
| | `year_to` | INTEGER | Sí | |
| | `fuel` | TEXT | No | |
| | `displacement_cc` | INTEGER | Sí | |
| | `power_cv` | INTEGER | Sí | |
| | `engine_code` | TEXT | Sí | |
| | `brand_key` | TEXT | No | Índice. La marca en minúsculas, sin tildes, espacios ni signos, salvo el `+` |
| | `name_key` | TEXT | No | El nombre, igual |
| | `engine_code_key` | TEXT | Sí | El código de motor, igual |
| | `identity_key` | TEXT | No | Único. Todo lo que identifica al modelo (`VEH-R003`) |
| `vehicle_unit` | `id` | TEXT | No | Clave primaria, UUID. Único junto con `workshop_id` |
| | `workshop_id` | TEXT | No | Clave ajena a `workshop` |
| | `model_id` | TEXT | No | Clave ajena a `vehicle_model`. Índice |
| | `alias` | TEXT | No | |
| | `plate` | TEXT | Sí | |
| | `vin` | TEXT | Sí | Único junto con `workshop_id` |
| | `year` | INTEGER | Sí | |
| | `mileage_km` | INTEGER | Sí | |
| | `color` | TEXT | Sí | |
| | `notes` | TEXT | Sí | |
| | `customer_id` | TEXT | Sí | Clave ajena, junto con `workshop_id`, a `customer`. Índice |
| | `photo_path` | TEXT | Sí | Único. Ruta relativa de la foto en el almacén (`DATA-R003`) |
| | `is_archived` | BOOLEAN | No | |
| | `created_at` | DATETIME | No | UTC |

- `identity_key` reúne marca, nombre, años, combustible, cilindrada, potencia y código de motor.
  Un índice único sobre las columnas no serviría: para SQLite, dos valores vacíos son distintos.
- El tipo no forma parte de la identidad: el mismo modelo no puede ser turismo y furgoneta a la
  vez.
- `vehicle_model` no lleva `workshop_id`: es común (ADR-0012).
- Dos migraciones: una crea las tablas y otra carga la lista de partida, que está en un CSV junto
  a ella. Sus identificadores son los mismos en todas las instalaciones. Una tercera añade
  `photo_path`, vacío en los coches que ya haya.
- Primero se guarda la foto nueva, luego se anota en el coche y al final se borra la anterior. Si se
  corta a medias puede sobrar un fichero, pero nunca faltar el que usa un coche.

## Registro de acciones

| Acción | Cuándo |
|---|---|
| `vehicle_model.created` | Se crea un modelo |
| `vehicle_model.updated` | Se corrige |
| `vehicle_model.deleted` | Se borra, con o sin sustituto |
| `vehicle_unit.deleted` | Se elimina un coche para siempre |

Las de los modelos se anotan sin `workshop_id`, porque afectan a toda la instalación. Lo que no
cambia nada no se anota, y la lista de partida tampoco. Los demás cambios en los coches no se
anotan: son el trabajo diario de cada taller, no administración (`DATA-R009`).

## Eventos

Ninguno.
