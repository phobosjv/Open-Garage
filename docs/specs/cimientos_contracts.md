# Contratos — `cimientos`

> **Fuente de verdad** (`API-R001`). Añadir es posible; cambiar o
> quitar, no.

## Formato de error (`API-R003`)

```json
{
  "error": {
    "code": "not_found",
    "message": "No se encontró el documento",
    "details": {}
  }
}
```

| `error.code` | HTTP | Origen |
|---|---|---|
| `validation_error` | 422 | `ValidationError`, o petición con formato incorrecto. Si el cuerpo no se puede ni leer, 400 y sin `details.fields` |
| `unauthenticated` | 401 | `UnauthenticatedError` |
| `invalid_credentials` | 401 | `InvalidCredentialsError` |
| `password_change_required` | 403 | `PasswordChangeRequiredError` |
| `too_many_attempts` | 429 | `TooManyAttemptsError` |
| `permission_denied` | 403 | `PermissionDeniedError` |
| `not_found` | 404 | `NotFoundError`, o ruta inexistente |
| `method_not_allowed` | 405 | Ruta existente con otro método |
| `conflict` | 409 | `ConflictError` |
| `domain_error` | 400 | Otro `DomainError` |
| `service_unavailable` | 503 | `ServiceUnavailableError` |
| `internal_error` | 500 | Cualquier otra excepción |

En `internal_error`, `details` contiene solo `request_id`. En `validation_error`,
`details.fields` lista los campos incorrectos **sin** el valor recibido. Los nombra como en
la petición, con el lugar delante: `body.new_password`, `query.limit`.

Toda respuesta lleva dos cabeceras:

- `X-Request-ID`. La genera el servidor; si el cliente envía una, se ignora.
- `Cache-Control: no-store`, salvo que la ruta indique otra cosa.

nginx rechaza con 413 cualquier envío de más de 1 MB, antes de que llegue a la API y por eso
sin este formato de error. La subida de documentos tiene su propio límite: ver
[`documents_contracts.md`](documents_contracts.md).

## Endpoints HTTP

### `GET /health`

**Autorización:** ninguna. Indica que el proceso responde.

**200** `{"status": "ok"}`

### `GET /health/ready`

**Autorización:** ninguna. Indica que la aplicación puede trabajar.

**200**

```json
{ "status": "ok", "checks": { "database": "ok", "storage": "ok" } }
```

**503** — mismo cuerpo, con `"status": "error"` y `"error"` en lo que falle.

| Comprobación | Pasa si |
|---|---|
| `database` | Responde a una consulta y está en la última migración |
| `storage` | Se puede escribir en `STORAGE_ROOT` |

Ninguno de los dos se publica en la web: solo los usa Docker.

### `GET /api/docs` y `GET /api/openapi.json`

Solo con `APP_ENV=development`. En producción responden 404.

## Registro de peticiones

Una línea JSON por petición:

| Campo | Ejemplo |
|---|---|
| `timestamp`, `level`, `event` | `2026-12-22T10:00:00Z`, `info`, `http_request` |
| `request_id` | UUID |
| `method`, `status`, `duration_ms` | `GET`, `200`, `12` |
| `route` | `/api/v1/vehicles/{vehicle_id}`: la plantilla, no la dirección real |

nginx registra método, ruta **sin parámetros**, estado y duración.

## Esquema de datos

Primera migración vacía, como raíz del historial. Convención de nombres:

| Elemento | Patrón |
|---|---|
| Clave primaria | `pk_<tabla>` |
| Clave ajena | `fk_<tabla>_<columna>_<tabla referida>` |
| Único | `uq_<tabla>_<columna>` |
| Índice | `ix_<tabla>_<columna>` |
| Comprobación | `ck_<tabla>_<nombre>` |

SQLite necesita restricciones con nombre para poder modificarlas en migraciones futuras.

## Servicios de Docker Compose

| Servicio | Arranca cuando | Puerto publicado |
|---|---|---|
| `migrate` | Siempre el primero; termina al acabar | Ninguno |
| `api` | `migrate` ha terminado bien | Ninguno |
| `worker` | `migrate` ha terminado bien | Ninguno, y sin red ([`ingestion`](ingestion_contracts.md)) |
| `web` | `api` está lista | `127.0.0.1:8080` |
| `ollama` | Solo con `--profile ia` | Ninguno |

Copias previas a migración: `BACKUP_TARGET_PATH/pre-migracion/<fecha>_<revision>.db`.
