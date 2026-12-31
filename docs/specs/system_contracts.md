# Contratos — `system` (estado del sistema y registro de administración)

> **Fuente de verdad** (`API-R001`). No se modifica un contrato existente sin
> autorización explícita. Añadir es posible; cambiar o quitar, no.

## La versión

```python
# backend/src/app/version.py
VERSION = "2026.12.31"
```

```ts
// frontend/src/version.ts
export const VERSION = '2026.12.31'
```

- `AAAA.MM.DD`, la fecha de la entrega. La segunda del mismo día, `AAAA.MM.DD.2` (`SYS-R005`).
- Una prueba de la web lee `backend/src/app/version.py` y comprueba que dice lo mismo.
- Es también la que lleva cada copia de seguridad en `app_version`
  ([`ops_contracts.md`](ops_contracts.md)). La descripción de la API sigue en `0.1.0`: cambia solo si
  cambia la API, y si llevara la fecha, `openapi.json` cambiaría en cada entrega.
- Se sube en un commit propio, `chore: versión AAAA.MM.DD`, justo antes de instalar.

## El latido

### Worker: `service_heartbeat`, en la base principal

Llega con la migración 0015.

| Tabla | Columna | Tipo | Nulo | Notas |
|---|---|---|---|---|
| `service_heartbeat` | `service` | TEXT | No | Clave. Hoy solo `worker` |
| | `beat_at` | DATETIME | No | UTC |

- El worker late al arrancar y luego cada 60 segundos, desde un hilo aparte: una transacción corta que
  pone `beat_at` (`PERS-R002`).
- No late mientras esté puesto el mantenimiento de una restauración (`OPS-R009`). Lo mira antes de cada
  latido.
- Si un latido falla, por ejemplo con la base ocupada, se anota en el registro del worker y se espera al
  siguiente. Nunca para el worker.

### `copias`: `heartbeat`, en `estado.db`

`estado.db` pasa a la versión 6, que añade `heartbeat`.

| Versión | Qué añade |
|---|---|
| 6 | `heartbeat` |

| Tabla | Columna | Tipo | Nulo | Notas |
|---|---|---|---|---|
| `heartbeat` | `service` | TEXT | No | Clave. Hoy solo `copias` |
| | `beat_at` | TEXT | No | UTC |

- `copias` late igual que el worker: al arrancar y cada 60 segundos, desde un hilo aparte, también
  mientras restaura.

## Endpoints HTTP

### `GET /api/v1/system-status`

**Autorización:** rol `admin`

**Respuesta 200**

```json
{
  "version": "2026.12.31",
  "database": { "revision": "0015", "up_to_date": true },
  "disks": [
    { "holds": ["database", "documents", "backups"], "state": "ok",
      "free_bytes": 47244640256, "total_bytes": 84825604096 }
  ],
  "services": [
    { "name": "worker", "state": "running", "last_seen_at": "2026-12-31T15:01:00Z" },
    { "name": "copias", "state": "running", "last_seen_at": "2026-12-31T15:00:40Z" }
  ]
}
```

- `version`: la de `version.py`.
- `database.revision`: la migración en la que está la base. `up_to_date`: si es la última que conoce
  este servidor.
- `disks`: uno por disco distinto, en este orden: el de la base de datos, el de los documentos y el de
  las copias. Si dos sitios comparten disco, ese disco sale una vez, con los dos en `holds`.
  - `holds`: `database`, `documents`, `backups`.
  - `state`: `ok`, `low` (menos de 5 GB), `full` (menos de 2 GB) o `missing` (`SYS-R004`).
  - `free_bytes`, `total_bytes`: `null` si es `missing`.
  - El disco de las copias sale `missing` cuando medirlo da el error de AC-202 de `ops`. Mirarlo no crea
    ninguna carpeta.
- `services`: `worker` y `copias`, en ese orden.
  - `state`: `running`, `stopped`, `never_seen` o `unknown` (`SYS-R003`).
  - `last_seen_at`: el último latido, o `null` si no lo hay o no se puede leer.
- No anota nada en `audit_log`: solo mira.

**Errores**

| Código | `error.code` | Cuándo |
|---|---|---|
| 401 | `unauthenticated` | Sin sesión |
| 403 | `permission_denied` | No es `admin` |

### `GET /api/v1/admin-actions`

**Autorización:** rol `admin`

Paginada (`API-R004`): `limit` de 1 a 50, 20 si no se dice; `offset`. La más reciente primero; a la
misma hora, por su `id`, para que una página no repita ni se salte ninguna.

```json
{
  "items": [
    { "id": "…", "occurred_at": "2026-12-31T15:31:30Z", "action": "backup.restored",
      "actor": "javier", "target": "2026-12-31 03:00", "target_gone": false },
    { "id": "…", "occurred_at": "2026-12-30T10:12:00Z", "action": "installation.logo_set",
      "actor": "javier", "target": null, "target_gone": false },
    { "id": "…", "occurred_at": "2026-12-25T09:00:00Z", "action": "category.deleted",
      "actor": null, "target": null, "target_gone": true }
  ],
  "total": 3, "limit": 20, "offset": 0
}
```

- Solo las acciones de la lista de `system_spec.md`, con sus condiciones (`SYS-R008`). `total` cuenta
  solo esas.
- `id`: el de la anotación en `audit_log`.
- `actor`: el usuario de quien lo hizo, también si su cuenta está desactivada. `null`: el servidor.
- `target`: el nombre de ahora, según la acción:
  - el taller, la categoría: su nombre;
  - la cuenta: su usuario;
  - el modelo: su marca, su modelo y sus años, como en la lista de modelos;
  - la copia: su fecha y su hora en la hora del servidor, sacadas de su nombre, o `null` si su nombre
    no se puede leer;
  - el destino: `s3: <servidor>` o `sftp: <servidor>`, o `null` si no había ninguno;
  - `null` en las que no son sobre nada.
- `target_gone`: lo que nombraba ya no existe. `target` es entonces `null`. Una copia que ya no existe no
  cuenta: su fecha va en el nombre. `category.deleted` y `vehicle_model.deleted` lo llevan siempre: lo
  borrado ya no existe, y su nombre no se busca.
- Los nombres los da cada contexto con un adaptador suyo que cumple un puerto de `ops`, en la misma
  sesión de lectura, como hace `documents` (`ARCH-R002`). Sin el filtro de taller: el `admin` ya ve los
  talleres, sus responsables, las categorías y los modelos.

**Errores**

| Código | `error.code` | Cuándo |
|---|---|---|
| 401 | `unauthenticated` | Sin sesión |
| 403 | `permission_denied` | No es `admin` |
| 422 | `validation_error` | `limit` u `offset` fuera de rango |

## Puertos

### `Heartbeats`

```python
class Service(StrEnum):
    WORKER = "worker"
    COPIAS = "copias"


class Heartbeats(Protocol):
    """Donde late un servicio: la base principal o `estado.db`."""

    def beat(self, service: Service, at: datetime) -> None: ...
    def last_beat(self, service: Service) -> datetime | None: ...
```

| Método | Precondiciones | Postcondiciones | Errores |
|---|---|---|---|
| `beat` | — | `beat_at` es `at` | `ServiceUnavailableError` si no se puede escribir |
| `last_beat` | — | El último, o `None` si nunca latió | `ServiceUnavailableError` si no se puede leer: el servicio sale `unknown` |

### `Disks`

```python
@dataclass(frozen=True)
class DiskUsage:
    device: int  # para juntar los sitios que comparten disco
    free_bytes: int
    total_bytes: int


class Disks(Protocol):
    def usage(self, place: Path) -> DiskUsage: ...
```

| Método | Precondiciones | Postcondiciones | Errores |
|---|---|---|---|
| `usage` | — | Lo del disco donde está `place`. No crea nada | `ServiceUnavailableError` si no se encuentra |

### `AdminActions`

```python
@dataclass(frozen=True)
class LoggedAction:
    """Una anotación de `audit_log`, con su identificador: `AuditEntry` no lo lleva."""

    id: str
    action: str
    target_id: str
    actor_account_id: str | None  # None: una orden del servidor
    workshop_id: str | None
    occurred_at: datetime


class AdminActions(Protocol):
    """Lee `audit_log`. No escribe nunca (`SYS-R009`)."""

    def page(
        self, actions: Collection[str], admin_workshops: Mapping[str, str], page: Page
    ) -> PagedResult[LoggedAction]: ...
```

| Método | Precondiciones | Postcondiciones | Errores |
|---|---|---|---|
| `page` | `admin_workshops`: cada cuenta `admin`, con su taller | Las de `actions`, la más reciente primero. `account.password_reset` solo si lo hizo el servidor, o un `admin` en otro taller que el suyo. `total` lo tiene en cuenta | — |

La condición va en la consulta, y no después: si no, `total` y las páginas no cuadrarían.

### Los nombres

Los cumple cada contexto con un adaptador suyo, en la misma sesión de lectura. Los une
`container_ops.py` (`ARCH-R002`).

```python
class WorkshopNames(Protocol):  # identity
    def of(self, workshop_ids: Collection[str]) -> Mapping[str, str]: ...
    def admin_workshops(self) -> Mapping[str, str]: ...


class AccountNames(Protocol):  # identity: el SqlAuthorNames de las anotaciones
    def of(self, account_ids: Collection[str]) -> Mapping[str, str]: ...


class CategoryNames(Protocol):  # taxonomy
    def of(self, category_ids: Collection[str]) -> Mapping[str, str]: ...


class ModelTitles(Protocol):  # vehicles
    def of(self, model_ids: Collection[str]) -> Mapping[str, str]: ...
```

| Método | Postcondiciones |
|---|---|
| `of` | Solo los que existen, con su nombre de ahora. Las cuentas desactivadas también. El modelo, como en la lista de modelos de la web: «SEAT Ibiza, 1999 a 2002», «…, 2001», «…, desde 2017» |
| `admin_workshops` | Cada cuenta `admin`, con su taller |

Todos los de una página se piden de una vez, no uno por línea.

## Web

| Dirección | Pantalla | Quién |
|---|---|---|
| `/administracion/estado` | Estado del sistema | `admin` |
| `/administracion/registro` | Registro de administración | `admin` |

- «Administración» enlaza a las dos, en este orden: Talleres, Estado del sistema, Copias de seguridad,
  Nombre y logo, Registro de administración y el manual.
- Las dos son como las demás de administración: a quien no es `admin`, la de una página que no existe.

### Estado del sistema

- Se mira al abrirla, y otra vez con «Volver a mirar».
- **Arriba, lo que va mal**, si algo va mal: lo mismo que dice el aviso del inicio (`SYS-R007`).
- **Espacio:**
  - cada disco, con lo que guarda («La base de datos, los documentos y las copias»), lo libre y el total;
  - si queda poco, lo dice; si está lleno, dice qué deja de funcionar (`system_spec.md`);
  - un disco `missing`: «No se encuentra el disco de las copias».
- **Documentos por preparar**, la cola de `GET /api/v1/jobs/summary`: pendientes, en curso y fallidos.
  - Los fallidos, por motivo, con su texto (tabla de abajo).
  - «Reintentar los fallidos» llama a `POST /api/v1/jobs/retries` y enseña la cola que devuelve. Solo
    se puede pulsar si hay alguno fallido.
- **Servicios:** «Preparar documentos» (el worker) y «Copias de seguridad» (`copias`). Cada uno:
  - «En marcha»;
  - «Parado desde el 31 de diciembre a las 14:02»;
  - «No ha arrancado nunca»;
  - «No se sabe: falta el disco de las copias».
- **Versión:**
  - la del servidor y la de la web;
  - si no son la misma, lo dice;
  - «Base de datos al día», o que no lo está.

| `reason` | Texto |
|---|---|
| `damaged` | El fichero está dañado |
| `protected` | El PDF tiene contraseña |
| `too_complex` | Demasiado grande para prepararlo |
| `storage_full` | No quedaba espacio |
| `interrupted` | Se cortó a medias |
| `unexpected_error` | Un error inesperado |
| Otro | Tal cual: es de una versión más nueva del servidor |

### El aviso del inicio

- Solo para el `admin`. Su inicio pide `GET /api/v1/system-status` al abrirse.
- Sale si algún servicio no está `running`, si algún disco no está `ok`, o si la versión del servidor no
  es la de la web (`SYS-R007`).
- Dice lo primero que va mal, y cuántas cosas más hay, con un enlace a «Estado del sistema».
- Si la petición falla, no sale nada.

### Registro de administración

- La más reciente primero, de 20 en 20, con «Ver más» al final mientras queden.
- Cada línea:
  - la fecha y la hora, en la del dispositivo;
  - quién («El servidor» si es `null`);
  - qué y sobre qué, con el texto de la tabla de abajo.
- Si lo que nombraba ya no existe, «(ya no existe)». En `category.deleted` y `vehicle_model.deleted`
  no: el texto ya lo dice.

| `action` | Texto |
|---|---|
| `workshop.created` | Creó el taller «…» |
| `workshop.renamed` | Cambió el nombre del taller «…» |
| `workshop.deactivated` | Desactivó el taller «…» |
| `workshop.reactivated` | Reactivó el taller «…» |
| `account.password_reset` | Restableció la contraseña de «…» |
| `account.made_admin` | Hizo administrador a «…» |
| `category.created` | Creó la categoría «…» |
| `category.renamed` | Cambió el nombre de la categoría «…» |
| `category.moved` | Movió la categoría «…» |
| `category.deleted` | Borró una categoría |
| `vehicle_model.updated` | Corrigió el modelo «…» |
| `vehicle_model.deleted` | Borró un modelo |
| `document_settings.changed` | Cambió el tamaño máximo de un documento |
| `installation.renamed` | Cambió el nombre de la aplicación |
| `installation.logo_set` | Puso otro logo |
| `installation.logo_removed` | Volvió al logo de Open Garage |
| `jobs.retried` | Reintentó los documentos que fallaron |
| `backup.exported` | Exportó la copia del … |
| `backup.downloaded` | Descargó la exportación de la copia del … |
| `backup.imported` | Importó la copia del … |
| `backup.fetched` | Trajo del destino la copia del … |
| `backup.restored` | Restauró la copia del … |
| `backup.destination_connected` | Conectó el destino … |
| `backup.destination_disconnected` | Desconectó el destino … |

Una acción que la web no conoce sale con su nombre tal cual.

## Registro

Mirar el estado o el registro no anota nada en `audit_log`.

## Eventos

Ninguno. El worker late en la base principal, y `copias` en `estado.db` (`ARCH-R004`).
