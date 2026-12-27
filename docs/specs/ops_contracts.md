# Contratos — `ops` (copias de seguridad)

> **Fuente de verdad** (`API-R001`). Añadir es posible; cambiar o quitar, no.

Lo común a toda la API (sesión, cuerpos y errores) está en [`identity_contracts.md`](identity_contracts.md).
Qué significa cada cosa, en [`ops_spec.md`](ops_spec.md).

## Configuración

| Variable | Valor | Si falta |
|---|---|---|
| `BACKUP_TARGET_PATH` | Ya existía. Dónde se guardan las copias. Puede ser otro disco | `./data/backups` |
| `BACKUP_HOUR` | Hora de la copia diaria, de 0 a 23, en la hora del servidor (`TZ`) | 3 |
| `TZ` | La zona horaria del servidor: la de `BACKUP_HOUR` y la de las fechas que se ven. `.env.example` trae `Europe/Madrid`. Una que no existe para el arranque con un error claro | `UTC` |
| `BACKUP_ENCRYPTION_KEY` | La clave de cifrado. Al menos 32 caracteres | No se sube ni se exporta nada (`OPS-R005`). La copia del servidor se hace igual |
| `COPIAS_MEMORY` | Tope de memoria del servicio `copias` | `256m` |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | El acceso propio de Google para Drive (ver «Google Drive con rclone») | No se puede conectar Drive |

- `.env.example` lleva los nombres con valores neutros (`SEC-R006`). La clave se crea al instalar con
  `openssl rand -base64 33`, que da 44 caracteres, y el manual de administración dice cómo guardarla.
- Al arrancar, una clave de menos de 32 caracteres para `copias` con un error claro, como un `SECRET_KEY`
  que no vale.

## El servicio `copias`

En `docker-compose.yml`, con su propia etapa del `Dockerfile`, `copias`: las mismas capas que la API, sin
LibreOffice, y con rclone desde la exportación: cifra en una carpeta del servidor, sin red.

- Nombre fijo, `taller-copias`, para que solo haya uno (`OPS-R010`).
- Monta `./data` (la base de datos y `secretos/`), `STORAGE_ROOT` y `BACKUP_TARGET_PATH`, como los demás.
- No publica ningún puerto (`FND-R006`). Tope de memoria `COPIAS_MEMORY`. Hasta la pieza que conecta
  Drive no tiene red, como el worker; desde ella, solo salida a internet.
- Cada 5 segundos mira si toca la copia diaria, si ha caducado la exportación y si hay encargos. Al
  arrancar, antes de nada, vacía `haciendose/`, da por cortado el encargo que estaba en curso, o deshace
  o termina la restauración cortada, borra de `entrada/` lo que dejó una subida cortada y el fichero que
  ya no va a importar nadie, y después rota. Si el mantenimiento sigue puesto, lo registra
  (`maintenance_left_on`).
- Espera a `migrate`, como la API y el worker. Con el mantenimiento puesto, `migrate` no toca la base y
  termina bien: la pone al día `copias` al terminar la restauración (`OPS-R009`).
- Lleva las migraciones, como la API: con ellas pone al día una base restaurada.
- La API y el worker también montan `BACKUP_TARGET_PATH`: la API deja los encargos y los ficheros
  importados, y los dos miran si hay mantenimiento.

## Lo que hay en `BACKUP_TARGET_PATH`

```
pre-migracion/                  ya existía: la copia previa a cada migración. No cambia
estado.db                       encargos, destino y lista de copias (OPS-R011)
copias/<id>/base.db             la base de datos de esa copia
copias/<id>/lista.json          qué es y qué ficheros usa
ficheros/ab/cd/<sha256>         el contenido de cada fichero, una sola vez
haciendose/                     lo que está a medias. Se vacía al empezar y al arrancar
exportacion/<id>/<fichero>      la última exportación y de qué copia es (OPS-R013)
entrada/                        el fichero importado: <uuid>.parcial mientras llega, y entero,
                                importacion.tar.bin hasta que copias lo importa
mantenimiento                   existe solo mientras se restaura
```

- `<id>` es la fecha y hora de la copia en UTC, `AAAAMMDDTHHMMSSZ`, más su origen: `diaria`, `manual`,
  `previa`, `importada` o `drive`. Por ejemplo, `20261226T020000Z-diaria`. Una carpeta con otro nombre no
  es una copia, y no se toca.
- Una copia pasa de `haciendose/` a `copias/` al terminar, de una vez (`OPS-R003`).
- Se hace en este orden: recorrer `STORAGE_ROOT` y guardar lo que falte, copiar la base de datos y
  comprobarla, y recorrer otra vez y guardar lo nuevo. La lista junta las dos vueltas. Al subir se guarda
  el fichero antes que el documento, y al eliminar se borra después: así está todo fichero que use la base
  copiada, aunque alguien suba o elimine a mitad.
- El contenido se comprueba mientras se copia, y se guarda con el `sha256` de lo leído: si el fichero cambia
  a mitad, queda una versión entera. En la segunda vuelta no se vuelve a leer uno que no ha cambiado de
  tamaño ni de fecha.
- `lista.json`:

```json
{
  "format": 1,
  "id": "20261226T020000Z-diaria",
  "origin": "daily",
  "created_at": "2026-12-26T02:00:00Z",
  "app_version": "0.9.0",
  "schema_revision": "0012",
  "files": { "ab/cd/abcd….pdf": "sha256 de su contenido" },
  "bytes": 115343360
}
```

`origin` es `daily`, `manual`, `before_restore`, `imported` o `from_drive`. `files` lleva todas las rutas
de `STORAGE_ROOT` en el momento de la copia. Ninguna ruta lleva datos de clientes (`DATA-R002`): son
`sha256` de contenido.

## `estado.db`

Una base SQLite aparte, en modo WAL (`PERS-R001`). No viaja en las copias ni en Drive.

No pasa por Alembic, que lleva solo la base principal: sus tablas las crea quien la abre primero, la
API o `copias`, y `PRAGMA user_version` dice la versión de su esquema (excepción de `PERS-R004`). Cada
tabla llega con la pieza que la usa: `backup_request`, con los encargos. Una versión del esquema solo
añade a la anterior. Quien abre una `estado.db` de una versión anterior la pone al día, en una
transacción y mirando otra vez la versión dentro de ella: si la abren dos a la vez, lo hace una sola.

| Versión | Qué añade |
|---|---|
| 1 | `backup_request` |
| 2 | `previous_backup_id` y `replacing_database`, en `backup_request` |

| Tabla | Columna | Tipo | Nulo | Notas |
|---|---|---|---|---|
| `backup_request` | `id` | TEXT | No | UUID |
| | `kind` | TEXT | No | `backup`, `upload`, `export`, `fetch`, `restore`, `connect`, `import` |
| | `backup_id` | TEXT | Sí | La copia a la que se refiere |
| | `status` | TEXT | No | `pending`, `running`, `done`, `failed` |
| | `reason` | TEXT | Sí | Ver «Motivos de fallo» |
| | `requested_by` | TEXT | Sí | Cuenta del `admin`. Vacío en la diaria |
| | `requested_at`, `started_at`, `finished_at` | TEXT | — | UTC |
| | `previous_backup_id` | TEXT | Sí | `restore`: su copia previa, en cuanto está hecha |
| | `replacing_database` | INTEGER | No | `restore`: 1 justo antes de sustituir la base. 0 por defecto |
| `destination` | `connected` | INTEGER | No | Una sola fila |
| | `key_fingerprint` | TEXT | Sí | `sha256("open-garage:" + clave)`, para notar un cambio de clave. No es la clave |
| | `last_upload_at`, `last_failure_at` | TEXT | Sí | |
| | `last_failure_reason` | TEXT | Sí | |
| `remote_backup` | `id` | TEXT | No | Copias que hay en Drive, según la última vez que se miró |
| `remote_deletion` | `name` | TEXT | No | Lo que la rotación quitó y falta quitar en Drive (`OPS-R006`) |

Los encargos `done` y `failed` se borran a los 30 días: no llevan datos de nadie.

Lo apuntado de una restauración solo avanza: guardar el encargo al terminar no lo borra.

## Encargos

- Se atienden de uno en uno, por orden de llegada (`OPS-R010`). Excepción: la diaria no la pide nadie.
  A su hora se apunta sola, ya en curso, y va antes que lo que esté esperando.
- Un encargo `restore` no entra si hay otro `pending` o `running`: `conflict`.
- Al arrancar, un encargo `running` pasa a `failed` con `interrupted`, salvo `restore`, que sigue los
  pasos de [`ops_spec.md`](ops_spec.md#restaurar-paso-a-paso).
- `upload` se pone a la cola solo tras cada copia nueva, si Drive está conectado y hay clave. Si falla,
  se repite a la hora (`OPS-R012`).
- `backup` hace una copia `manual` y rota después.
- Si `estado.db` no se puede abrir, `copias` no vuelve a mirar los encargos hasta pasada una hora: un
  disco que no está no llena los registros (`OPS-R012`).

### Motivos de fallo

| Motivo | Cuándo |
|---|---|
| `unexpected_error` | Un error que no estaba previsto. El detalle queda en el registro del servidor, sin datos |
| `interrupted` | `copias` se paró a mitad |
| `storage_full` | No cabe (`OPS-R004`) |
| `target_unavailable` | No se puede escribir en `BACKUP_TARGET_PATH`: el disco no está montado |
| `no_key` | Falta `BACKUP_ENCRYPTION_KEY` o es corta |
| `not_connected` | Drive no está conectado |
| `remote_unauthorized` | Google no acepta el permiso: revocado o caducado |
| `remote_full` | Drive está lleno |
| `remote_unreachable` | No se llega a Google: sin internet |
| `wrong_key` | El fichero o la copia de Drive no se abre con esta clave |
| `not_an_export` | El fichero importado no es una exportación de Open Garage |
| `damaged` | La copia no pasa la comprobación: base de datos dañada o ficheros que no cuadran |
| `newer_version` | La copia es de una versión más nueva de la aplicación |
| `migration_failed` | La base restaurada no se pudo poner al día. Se volvió a la copia previa |

Pueden aparecer motivos nuevos: la pantalla debe tener un texto para el que no conozca.

## Endpoints HTTP

Todas, solo `admin` (`permission_denied` a los demás). Durante el mantenimiento, todas responden
`service_unavailable` (ver «Mantenimiento»).

Si no se puede usar `BACKUP_TARGET_PATH`, porque su disco no está montado, las que lo necesitan
responden **503** `service_unavailable` con `details: { "reason": "target_unavailable" }`. Si está
lleno, **507** `storage_full`. La lista de copias sale entonces vacía: no hay ninguna que ver.

| Ruta | Qué hace |
|---|---|
| `GET /api/v1/backup-status` | El estado de todo |
| `GET /api/v1/backups` | Las copias del servidor |
| `POST /api/v1/backups` | Hacer una copia ahora |
| `POST /api/v1/backups/{backup_id}/restorations` | Restaurarla |
| `POST /api/v1/backups/{backup_id}/exports` | Exportarla |
| `GET /api/v1/backup-exports/current` | La última exportación |
| `GET /api/v1/backup-exports/current/file` | Descargarla |
| `POST /api/v1/backup-imports` | Subir un fichero exportado |
| `PUT /api/v1/backup-destination` | Conectar Drive |
| `DELETE /api/v1/backup-destination` | Desconectarlo |
| `POST /api/v1/backup-uploads` | Subir a Drive ahora |
| `POST /api/v1/remote-backups/{backup_id}/fetches` | Traer una copia de Drive al servidor |
| `GET /api/v1/backup-requests/{request_id}` | Cómo va un encargo |

Lo que deja un encargo responde **202** con el encargo:

```json
{ "id": "…", "kind": "export", "status": "pending", "reason": null, "backup_id": "…",
  "requested_at": "2026-12-26T09:12:00Z", "finished_at": null }
```

### `GET /api/v1/backup-status`

**200**:

```json
{
  "has_key": true,
  "key_changed": false,
  "free_bytes": 52000000000,
  "next_daily_at": "2026-12-27T02:00:00Z",
  "last_backup": { "id": "…", "label": "2026-12-26 03:00", "bytes": 115343360 },
  "destination": {
    "connected": true,
    "folder": "open-garage-exportaciones",
    "last_upload_at": "2026-12-26T02:04:00Z",
    "last_failure_at": null,
    "last_failure_reason": null,
    "remote_backups": ["20261226T020000Z-diaria", "…"]
  },
  "requests": [ { "id": "…", "kind": "upload", "status": "running", "…": "…" } ],
  "last_failure": { "kind": "backup", "reason": "storage_full", "at": "…" }
}
```

- `requests`: los `pending` y `running`, en orden.
- `last_failure`: el último encargo fallido de los 7 últimos días, o `null`.
- `key_changed`: la clave de `.env` no es la de la última subida.
- Nunca lleva el permiso de Drive ni la clave (`SEC-R015`, `OPS-R007`).

### `GET /api/v1/backups`

Paginada (`API-R004`): `limit` de 1 a 50, 20 si no se dice; `offset`. La más reciente primero.

```json
{
  "items": [
    { "id": "20261226T020000Z-diaria", "label": "2026-12-26 03:00", "origin": "daily",
      "bytes": 115343360, "in_drive": true, "expires_at": null }
  ],
  "total": 9, "limit": 20, "offset": 0
}
```

- `label`: fecha y hora en la del servidor, como se escribe para restaurar.
- `bytes`: `null` si la lista de esa copia no se puede leer. La copia se ve igual.
- `expires_at`: cuándo se borra una `before_restore`, `imported` o `from_drive`. `null` en las demás.

### `POST /api/v1/backups/{backup_id}/restorations`

```json
{ "password": "…", "confirmation": "2026-12-26 03:00" }
```

| Código | `error.code` | Cuándo |
|---|---|---|
| 202 | — | Encargo `restore` |
| 404 | `not_found` | No hay esa copia |
| 409 | `conflict` | Hay otro encargo pendiente o en curso |
| 422 | `validation_error` | Contraseña equivocada (`body.password`) o fecha que no es la de la copia (`body.confirmation`) |
| 429 | `too_many_attempts` | Como al entrar (`SEC-R004`) |

Se comprueba en este orden: que la copia exista, la fecha, la contraseña y, al apuntar el encargo, que no
haya otro. La fecha se compara con `label` sin los espacios de los extremos.

La contraseña no se guarda ni se registra (`SEC-R001`).

### `POST /api/v1/backups/{backup_id}/exports`

Sin cuerpo. Exporta la copia elegida, tal cual. Para exportar lo de este momento, antes se hace una con
`POST /api/v1/backups`.

**202**: encargo `export`. **404** si no está. **409** `conflict` sin clave: «Falta la clave de cifrado
en el servidor».

### `GET /api/v1/backup-exports/current`

**200**: `{ "backup_id": "…", "label": "…", "file_name": "open-garage-2026-12-26-0300.tar.bin",
"bytes": 115400000, "expires_at": "…" }`. **404** si no hay ninguna o ha caducado.

### `GET /api/v1/backup-exports/current/file`

El fichero, con `Content-Disposition: attachment` y `Cache-Control: no-store`. **404** como arriba.

### `POST /api/v1/backup-imports`

`multipart/form-data`, con el fichero en `file` y nada más. Se escribe en `entrada/` y deja un encargo
`import`, que lo comprueba y lo convierte en una copia `imported`. Restaurarla es otro paso.

| Código | `error.code` | Cuándo |
|---|---|---|
| 202 | — | Encargo `import` |
| 409 | `conflict` | Falta la clave, o ya hay un fichero esperando: un encargo `import` pendiente o en curso |
| 411 | `validation_error` | La petición no dice cuánto ocupa |
| 422 | `validation_error` | No empieza como un fichero cifrado por rclone (`body.file`), no lleva fichero (`body.file`), o el formulario lleva otra cosa (`body`) |
| 507 | `storage_full` | No cabe, con su margen (`OPS-R004`), según su tamaño anunciado y mientras llega |

Antes de escribir en disco se comprueban el tamaño anunciado y los primeros bytes (`API-R005`). La API lee
el formulario según llega y lo escribe directamente en `entrada/`: el lector habitual lo guardaría antes
entero en el disco del contenedor. Mientras llega, cada 256 MB vuelve a mirar si cabe lo que falta.

El encargo `import`, en `copias`:

1. Comprueba que cabe lo que ocupa el fichero cifrado, con su margen. Si no, `storage_full`.
2. Lo descifra con `rclone cat`, al vuelo, y lee el `tar` según sale: `lista.json`, `base.db` y
   `ficheros/ab/cd/<sha256>`, en `haciendose/<id>/` y `ficheros/`. Cada contenido se comprueba con su
   `sha256`.
3. Si no se abre con esta clave, `wrong_key`. Si se abre a mitad y luego no, `damaged`. Si no lo cifró
   rclone, o el `tar` no es el de una exportación (otro miembro, sin lista o sin base de datos, una lista
   que no se entiende), `not_an_export`. Si falta un contenido de la lista o la base de datos no pasa
   `PRAGMA integrity_check`, `damaged`.
4. La copia lleva la fecha de la importación, `<id>` acabado en `importada`, y caduca 2 días después. La
   fecha de sus datos sigue en el nombre del fichero que se subió. Su `lista.json` es la del fichero, con
   esa fecha y ese origen.
5. El fichero se borra al terminar, salga bien o mal. Queda `backup.imported`.

Una copia de una versión más nueva se importa igual: se rechaza al restaurarla (`newer_version`).

### `PUT /api/v1/backup-destination`

```json
{ "token": "lo que imprime rclone authorize, entero o solo el {…}" }
```

Guarda el permiso en `secretos/` y deja un encargo `connect`, que crea la carpeta en Drive y comprueba que
puede escribir y borrar en ella. Si falla, el permiso se borra.

| Código | `error.code` | Cuándo |
|---|---|---|
| 202 | — | Encargo `connect` |
| 409 | `conflict` | Falta la clave |
| 422 | `validation_error` | No es un permiso de rclone con token de renovación (`body.token`) |

### `DELETE /api/v1/backup-destination`

Borra el permiso. No borra nada en Drive. **204**.

### `POST /api/v1/backup-uploads`

**202**: encargo `upload`. **409** `conflict` sin Drive conectado o sin clave.

### `POST /api/v1/remote-backups/{backup_id}/fetches`

**202**: encargo `fetch`. **404** si no está en la última lista de Drive. **409** como `backup-uploads`.

### `GET /api/v1/backup-requests/{request_id}`

**200**: el encargo. **404** si no existe o ya se borró.

## Mantenimiento

- Existe `BACKUP_TARGET_PATH/mantenimiento` solo durante una restauración.
- `migrate` tampoco toca la base mientras existe.
- Mientras existe, la API responde a todo **503** `service_unavailable`, con
  `details: { "reason": "restoring" }`. Salvo la salud, `/health` y `/health/ready`, que siguen
  respondiendo: Docker no debe dar la API por averiada mientras se restaura.
- El worker no toma trabajos y lo mira antes de cada uno.
- La web, al recibir ese error, enseña a cualquiera «Se está restaurando una copia. Vuelve a intentarlo en
  unos minutos», sin menú, y pregunta otra vez cada 10 segundos.

## Google Drive con rclone

- Remoto `drive` con `scope = drive.file`, `client_id` y `client_secret` del acceso propio de Google y el
  token pegado. Encima, un remoto `crypt` con `filename_encryption = standard`,
  `directory_name_encryption = true`, `password` = la clave (pasada por `rclone obscure`) y sin
  `password2`.
- El `client_id` y el `client_secret` van en `.env`: son de la instalación y no cambian solos.
- El permiso se pide en un ordenador con navegador, con `rclone authorize "drive"` y la configuración en
  JSON y base64: `client_id`, `client_secret` y `scope = drive.file`. El panel enseña la orden con huecos
  para los dos valores, que el `admin` tiene porque los puso en `.env`: ninguna respuesta los devuelve
  (`SEC-R015`). Que `rclone authorize` acepta `drive.file` así se comprueba en la primera pieza que
  conecte Drive, y el manual cuenta la orden que funcione.
- El permiso vive en `./data/secretos/drive.conf`, con permisos `0600`. `copias` lo reescribe cuando
  Google lo renueva. `secretos/` no entra en las copias.
- Carpeta en Drive: `open-garage-exportaciones/<huella>/`, con los 8 primeros caracteres de
  `key_fingerprint`. Con otra clave se empieza en otra carpeta, y la de antes no se toca.
- Se sube `copias/` y `ficheros/` con `rclone copy` (`OPS-R006`). Luego se borra en Drive cada nombre de
  `remote_deletion`, con `--drive-use-trash=false`, y se quita de la tabla.
- Los mensajes de rclone nunca se guardan ni se muestran. Se traducen a un motivo (`OPS-R012`).

## La exportación

- `open-garage-AAAA-MM-DD-HHMM.tar.bin`: un `tar` con `lista.json`, `base.db` y `ficheros/` de esa copia,
  cifrado con el `crypt` de rclone sobre una carpeta local, con los nombres sin cifrar. Por eso termina en
  `.bin`, y así hay que dejarlo para abrirlo con rclone.
- Se abre en cualquier ordenador configurando en rclone un remoto `crypt` sobre la carpeta del fichero,
  con la misma clave y `filename_encryption = off`. El manual de administración lo cuenta.
- El `tar` se hace al vuelo y va directo a `rclone rcat`: nada se guarda sin cifrar. Lleva `lista.json` y
  `base.db` primero, y después cada contenido una vez, en `ficheros/ab/cd/<sha256>`.
- Antes de empezar se comprueba que cabe, con su margen (`OPS-R004`): lo que ocupa la copia, más lo que
  añaden el `tar` y el cifrado. Si no, el encargo falla con `storage_full`.
- Se hace en `haciendose/` y solo al terminar bien sustituye a la anterior, de una vez. Si falla, la
  anterior se queda. La fecha del fichero es cuándo se terminó: a las 24 horas, la API deja de darla y
  `copias` la borra.
- La clave llega a rclone ofuscada (`rclone obscure`, por su entrada) y en el entorno, nunca en la línea de
  órdenes. rclone no recibe nada más de `.env`, ni lee una configuración suya.

## Puertos

```python
class BackupStore(Protocol):
    """Las copias del servidor, en BACKUP_TARGET_PATH."""

    def free_bytes(self) -> int: ...
    def list(self) -> Sequence[Backup]: ...
    def missing_files(self, contents: Mapping[str, str]) -> Collection[str]: ...  # hashes
    def begin(self, backup_id: str) -> PendingBackup: ...
    def manifest(self, backup_id: str) -> Manifest: ...  # BackupFailedError(DAMAGED) si no vale
    def manifest_file(self, backup_id: str) -> Path: ...  # su lista.json, para exportarla tal cual
    def database_of(self, backup_id: str) -> Path: ...  # su base.db
    def open_content(self, sha256: str) -> AbstractContextManager[BinaryIO]: ...  # DAMAGED si falta
    def remove(self, backup_id: str) -> None: ...
    def remove_unused_files(self) -> int: ...  # nunca mientras se hace una copia
    def discard_unfinished(self) -> None: ...  # lo que dejó a medias un corte


class PendingBackup(Protocol):
    """La que se está haciendo, en haciendose/<id>/. Nadie la ve hasta finish (OPS-R003)."""

    @property
    def database(self) -> Path: ...  # donde va su base.db
    def add_content(self, content: BinaryIO) -> str: ...  # el sha256 de lo que ha leído
    def finish(self, manifest: Manifest) -> None: ...  # lista.json, y a copias/ de una vez
    def abandon(self) -> None: ...


class LiveDatabase(Protocol):
    """La base de datos principal."""

    def size(self) -> int: ...  # con lo que aún está en el WAL
    def copy_to(self, target: Path) -> int: ...  # copia en caliente de SQLite; lo que ocupa
    def replace_with(self, source: Path) -> None: ...  # de una vez, con la copia de SQLite
    def schema_revision(self, database: Path) -> str: ...
    def is_sound(self, database: Path) -> bool: ...  # PRAGMA integrity_check
    def knows_revision(self, revision: str) -> bool: ...  # exacta; si no, es de una versión más nueva
    def upgrade(self) -> None: ...  # las migraciones; BackupFailedError(MIGRATION_FAILED)


@dataclass(frozen=True)
class SourceFile:
    path: str  # relativa a STORAGE_ROOT
    sha256: str
    size: int
    changed_ns: int


class SourceFiles(Protocol):
    """STORAGE_ROOT. Solo se lee."""

    def scan(self, known: Collection[SourceFile]) -> Sequence[SourceFile]: ...
    def open(self, path: str) -> AbstractContextManager[BinaryIO]: ...


class StoredFiles(Protocol):
    """STORAGE_ROOT al restaurar. Solo se escribe con el mantenimiento puesto (OPS-R009)."""

    def put(self, path: str, content: BinaryIO, sha256: str) -> None: ...  # DAMAGED, STORAGE_FULL
    def delete(self, path: str) -> None: ...  # no falla si ya no estaba


class RemoteMirror(Protocol):
    """Drive, cifrado. Detrás está rclone (ARCH-R003)."""

    def connect(self) -> None: ...
    def upload(self, local_root: Path) -> None: ...
    def delete(self, names: Collection[str]) -> None: ...
    def list_backups(self) -> Sequence[str]: ...
    def fetch(self, backup_id: str, into: Path, skip: Collection[str]) -> None: ...


class ExportPacker(Protocol):
    def pack(self, backup: Backup, target: Path) -> Path: ...  # NO_KEY, DAMAGED, STORAGE_FULL
    # Lo guarda en `into` y devuelve la lista que trae. WRONG_KEY, NOT_AN_EXPORT o DAMAGED.
    def unpack(self, source: Path, into: PendingBackup) -> Manifest: ...


class ExportFolder(Protocol):
    """exportacion/: solo la última (OPS-R013)."""

    def workspace(self) -> AbstractContextManager[Path]: ...  # en haciendose/, se borra al salir
    def keep(self, file: Path, backup: Backup, finished_at: datetime) -> None: ...  # sustituye
    def current(self) -> ExportFile | None: ...  # la última, aunque haya caducado
    def remove(self) -> None: ...


class ImportInbox(Protocol):
    """entrada/: el fichero importado."""

    def receive(self) -> IncomingFile: ...  # <uuid>.parcial: write, keep (pasa a esperar) o discard
    def waiting(self) -> WaitingImport | None: ...  # el que espera, entero: ruta y tamaño
    def remove_waiting(self) -> None: ...  # al terminar de importarlo, salga bien o mal
    def remove_partial(self) -> None: ...  # al arrancar copias: lo que dejó una subida cortada


class OpsState(Protocol):
    """estado.db (OPS-R011)."""

    def enqueue(self, request: BackupRequest) -> None: ...
    def enqueue_alone(self, request: BackupRequest) -> bool: ...  # restore: falso si hay otro abierto
    def take_next(self, now: datetime) -> BackupRequest | None: ...
    def save(self, request: BackupRequest) -> None: ...
    def destination(self) -> Destination: ...
    def save_destination(self, destination: Destination) -> None: ...


class Maintenance(Protocol):
    def is_on(self) -> bool: ...
    def turn_on(self) -> None: ...
    def turn_off(self) -> None: ...


class PasswordCheck(Protocol):
    """La contraseña de quien pide restaurar. Cuenta como un intento de entrar (SEC-R004)."""

    def confirm_password(self, actor: Principal, password: str) -> bool: ...  # TooManyAttemptsError


class Sessions(Protocol):
    def close_all_sessions(self) -> None: ...  # las de todas las cuentas, en la base restaurada


class InstallLog(Protocol):
    """audit_log, en la base principal (OPS-R014)."""

    def record(self, entry: AuditEntry) -> None: ...  # en su propia transacción
```

De `identity`, por sus casos de uso públicos (`ARCH-R002`): comprobar la contraseña de una cuenta, con el
límite de intentos (`Access.confirm_password` cumple `PasswordCheck`), y cerrar todas las sesiones
(`Access.close_all_sessions` cumple `Sessions`).

- `StoredFiles.put` escribe al lado, comprueba el `sha256` de lo escrito y solo entonces lo pone en su
  ruta, de una vez. Toda ruta se valida contra `STORAGE_ROOT` (`SEC-R008`).
- `LiveDatabase.upgrade` usa las mismas migraciones que al arrancar la API, con su copia
  pre-migración. Por eso la imagen de `copias` lleva `alembic/`.

- `enqueue_alone` mira si hay otro encargo pendiente o en curso y apunta el nuevo en la misma
  transacción: dos peticiones a la vez no dejan dos restauraciones.
- `Maintenance.is_on` mira si existe el fichero `mantenimiento`. Si el disco de las copias no está, no
  hay mantenimiento: sin él no se puede estar restaurando.

## Web

| Dirección | Pantalla | Quién |
|---|---|---|
| `/administracion/copias` | Copias de seguridad | `admin` |

- «Administración» enlaza a ella.
- Arriba, el estado: la última copia y la próxima, el espacio libre, si hay clave, Drive y el último
  fallo, con su texto. Debajo, «Hacer una copia ahora».
- La lista de copias, con su fecha, su origen, su tamaño y si está en Drive. En cada una, «Exportar» y
  «Restaurar». Mientras haya una exportación pedida, «Exportar» no se puede pulsar: otra la sustituiría.
- «Exportación»: la última, con su copia, su tamaño y hasta cuándo se descarga. «Descargar» es un enlace
  al fichero: el navegador lo guarda directamente en el disco. Leído por la web, uno de muchos GB no
  cabría en su memoria.
- «Restaurar» abre una ventana que dice que se sustituyen los datos de **todos** los talleres, pide la
  contraseña y la fecha, y no deja pegar en la fecha.
- Drive: «Conectar» con un cuadro para pegar el permiso y un enlace al capítulo del manual, o «Subir
  ahora», «Desconectar» y las copias que hay allí, con «Traer al servidor».
- «Importar una copia», con el avance de la subida, como al subir un documento. Antes de enviarlo, la web
  comprueba lo que puede: que haya clave, que no haya otra importación esperando, que no pase de 64 GB,
  que quepa con el margen de `OPS-R004` y que empiece como un fichero cifrado por rclone. Si el servidor
  corta un envío a medias, el navegador solo ve un fallo de la red.
- Un encargo en marcha se ve en la pantalla, que pregunta cada 5 segundos mientras haya alguno.
- nginx: `client_max_body_size` de 64G solo en `= /api/v1/backup-imports`, sin guardar el cuerpo antes de
  pasarlo (`proxy_request_buffering off`). Quien decide si cabe es la API.

## Registro

| `audit_log.action` | Cuándo |
|---|---|
| `backup.exported` | Al terminar una exportación |
| `backup.downloaded` | Al descargarla |
| `backup.imported` | Al aceptar un fichero importado |
| `backup.fetched` | Al traer una copia de Drive |
| `backup.restored` | Al terminar una restauración, en la base ya restaurada (`OPS-R014`) |
| `backup.destination_connected` / `backup.destination_disconnected` | Al conectar y desconectar Drive |

Sin nombres de documentos ni datos de talleres: solo quién, cuándo y qué copia.

## Eventos

Ninguno. La API y `copias` se hablan por `estado.db` (`ARCH-R004`).
