# Contratos — `customers`

> **Fuente de verdad** (`API-R001`). Añadir es posible; cambiar o quitar, no.

Lo común a toda la API (sesión, cuerpos, errores y paginación) está en
[`identity_contracts.md`](identity_contracts.md). Los límites de cada campo, en
[`customers_spec.md`](customers_spec.md). El cliente de un coche, en
[`vehicles_contracts.md`](vehicles_contracts.md).

## Endpoints HTTP

| Ruta | Quién |
|---|---|
| `GET /api/v1/customers` | Cualquier sesión, solo su taller |
| `POST /api/v1/customers` | Cualquier sesión, solo su taller |
| `GET /api/v1/customers/{customer_id}` | Cualquier sesión, solo su taller |
| `PATCH /api/v1/customers/{customer_id}` | Cualquier sesión, solo su taller |
| `DELETE /api/v1/customers/{customer_id}` | `owner` y `admin`, solo su taller |
| `POST /api/v1/customer-searches` | Cualquier sesión, solo su taller. En [`search`](search_contracts.md) |

- Con un rol que no figura en la tabla se responde 403 `permission_denied`, exista o no el
  cliente.
- El taller sale siempre de la sesión (`WKS-R002`). Un cliente de otro taller responde 404,
  igual que uno que no existe (`WKS-R004`).

### Objeto común: cliente

```json
{
  "id": "5b0c9d7e-14f2-4c83-a6d9-2e7f81b3c640",
  "name": "Paco, el del bar",
  "phone": "+34600000000",
  "notes": null,
  "created_at": "2026-12-23T10:00:00Z"
}
```

`phone` y `notes` son `null` si no se conocen. No lleva el taller ni sus coches: se piden con
`GET /api/v1/vehicles?customer_id=…`.

### `GET /api/v1/customers`

Los clientes del taller, por nombre, sin distinguir mayúsculas ni tildes. **200**, colección de
clientes.

### `POST /api/v1/customers`

```json
{ "name": "Paco, el del bar", "phone": "+34 600 00 00 00" }
```

Solo `name` es obligatorio. Los demás se pueden omitir o enviar como `null`.

**201**: el cliente.

| Código | `error.code` | Cuándo | `details` |
|---|---|---|---|
| 422 | `validation_error` | Un dato no es válido | `fields`: el campo |

### `GET /api/v1/customers/{customer_id}`

**200**: el cliente. **404** `not_found` si no existe o es de otro taller.

### `PATCH /api/v1/customers/{customer_id}`

```json
{ "phone": null, "notes": "Llamar por la tarde" }
```

Admite los campos del alta. Uno omitido no cambia. `null` vacía `phone` y `notes`; `name` no lo
admite.

**200**: el cliente, también si ya estaba así.

| Código | `error.code` | Cuándo | `details` |
|---|---|---|---|
| 404 | `not_found` | No existe o es de otro taller | |
| 422 | `validation_error` | No se indica ningún cambio | `fields`: `body` |
| 422 | `validation_error` | Un dato no es válido | `fields`: el campo |

### `DELETE /api/v1/customers/{customer_id}`

Borra la ficha para siempre. Sus coches, también los archivados, se quedan sin cliente
(`CUS-R006`). **204**, sin decir si había alguno: se pueden consultar antes.

**404** `not_found` si no existe o es de otro taller.

## Puertos

```python
class CustomerRepository(Protocol):
    def list_page(self, workshop_id: str, page: Page) -> PagedResult[Customer]: ...
    def search(
        self, workshop_id: str, words: Collection[SearchWord], page: Page
    ) -> PagedResult[Customer]: ...  # E8
    def get(self, workshop_id: str, customer_id: str) -> Customer | None: ...
    def add(self, customer: Customer) -> None: ...
    def update(self, customer: Customer) -> None: ...
    def delete(self, workshop_id: str, customer_id: str) -> None: ...


class CustomerVehicles(Protocol):
    """Los coches de un cliente, vistos desde fuera de `vehicles`."""

    def release(self, workshop_id: str, customer_id: str) -> None: ...


class CustomersStore(Protocol):
    """Todo dentro de una misma transaccion (DATA-R009)."""

    customers: CustomerRepository
    vehicles: CustomerVehicles
    audit: AuditLog


CustomersTransaction = Callable[[], AbstractContextManager[CustomersStore]]
```

| Método | Qué garantiza |
|---|---|
| `CustomerRepository` | Exige el taller, como argumento o dentro del cliente que se guarda (`WKS-R003`) |
| `update` y `delete` | `NotFoundError` si no existe o es de otro taller |
| `release` | Deja sin cliente a sus coches de ese taller, también a los archivados. No devuelve nada |
| `CustomersTransaction` | Hay dos: una para escribir y otra solo para leer |

`CustomerVehicles` lo define `customers` y lo cumple un adaptador de `vehicles`. `container.py`
los une (`ARCH-R002`, `ARCH-R005`).

## Esquema de datos

| Tabla | Columna | Tipo | Nulo | Notas |
|---|---|---|---|---|
| `customer` | `id` | TEXT | No | Clave primaria, UUID |
| | `workshop_id` | TEXT | No | Clave ajena a `workshop`. Único junto con `id` |
| | `name` | TEXT | No | Tal como se muestra |
| | `name_key` | TEXT | No | En minúsculas y sin tildes, para ordenar |
| | `phone` | TEXT | Sí | Solo cifras, con `+` delante si lo llevaba |
| | `notes` | TEXT | Sí | |
| | `created_at` | DATETIME | No | UTC |
| `vehicle_unit` | `customer_id` | TEXT | Sí | Clave ajena, junto con `workshop_id`, a `customer`. Índice |

- La clave ajena doble hace que la propia base de datos impida unir un coche y un cliente de
  talleres distintos (`CUS-R003`), aunque el código fallara.
- Las conexiones activan `secure_delete`, para que SQLite sobrescriba lo que se borra
  (`DATA-R014`). La imagen de Docker ya lo trae activado, pero depende de cómo compile SQLite
  Debian.
- Una migración crea la tabla y añade la columna. Los coches que ya existan quedan sin cliente.

## Registro de acciones

| Acción | Cuándo |
|---|---|
| `customer.deleted` | Se borra un cliente |

Se anota con el taller y el identificador del cliente, nunca su nombre. Crear y modificar no se
anota: es el trabajo diario de cada taller, no administración (`DATA-R009`).

## Eventos

Ninguno.
