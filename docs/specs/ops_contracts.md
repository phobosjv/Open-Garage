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

- `.env.example` lleva los nombres con valores neutros (`SEC-R006`). La clave se crea al instalar con
  `openssl rand -base64 33`, que da 44 caracteres, y el manual de administración dice cómo guardarla.
- Al arrancar, una clave de menos de 32 caracteres para `copias` con un error claro, como un `SECRET_KEY`
  que no vale.

## El servicio `copias`

En `docker-compose.yml`, con su propia etapa del `Dockerfile`, `copias`: las mismas capas que la API, sin
LibreOffice, y con rclone: cifra lo que se exporta y lo que sube al destino. rclone va en
una versión fija, descargada de rclone.org y comprobada por su sha256 (`backend/instalar-rclone.sh`), la
misma en la CI: la de Debian es de 2022 y no sabe hacer de servidor S3, que es como se prueba ese
destino.

- Nombre fijo, `taller-copias`, para que solo haya uno (`OPS-R010`).
- Monta `./data` (la base de datos y `secretos/`), `STORAGE_ROOT` y `BACKUP_TARGET_PATH`, como los demás.
- No publica ningún puerto (`FND-R006`). Tope de memoria `COPIAS_MEMORY`. Tiene una red de Docker solo
  suya, `salida-copias`: por ella sale al destino, en internet o en la red local (un NAS), y ningún otro
  contenedor está en ella. El worker sigue sin red.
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
  `previa`, `importada` o `drive`, la traída del destino. Por ejemplo, `20261226T020000Z-diaria`. Una
  carpeta con otro nombre no es una copia, y no se toca.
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
  "app_version": "2026.12.26",
  "schema_revision": "0012",
  "files": { "ab/cd/abcd….pdf": "sha256 de su contenido" },
  "bytes": 115343360
}
```

`app_version` es la versión de la entrega que hizo la copia, `AAAA.MM.DD` (`SYS-R005`). Las de antes
de ADR-0028 dicen `0.1.0`.

`origin` es `daily`, `manual`, `before_restore`, `imported` o `from_drive`, la traída del destino.
`from_drive` y `drive` vienen de cuando el destino era Drive, y no cambian (ADR-0025). `files` lleva
todas las rutas de `STORAGE_ROOT` en el momento de la copia. Ninguna ruta lleva datos de clientes
(`DATA-R002`): son `sha256` de contenido.

## `estado.db`

Una base SQLite aparte, en modo WAL (`PERS-R001`). No viaja en las copias ni al destino.

No pasa por Alembic, que lleva solo la base principal: sus tablas las crea quien la abre primero, la
API o `copias`, y `PRAGMA user_version` dice la versión de su esquema (excepción de `PERS-R004`). Cada
tabla llega con la pieza que la usa: `backup_request`, con los encargos, `destination`, con el
destino, `remote_deletion`, con la subida, `remote_backup`, con lo que hay en el destino, y
`heartbeat`, con el estado del sistema ([`system_contracts.md`](system_contracts.md)). Una
versión del esquema solo añade a la anterior. Quien abre una `estado.db` de una versión anterior la
pone al día, en una transacción y mirando otra vez la versión dentro de ella: si la abren
dos a la vez, lo hace una sola.

| Versión | Qué añade |
|---|---|
| 1 | `backup_request` |
| 2 | `previous_backup_id` y `replacing_database`, en `backup_request` |
| 3 | `destination`, con una sola fila. Sin ella, no hay destino |
| 4 | `remote_deletion` |
| 5 | `remote_backup` |
| 6 | `heartbeat` (ADR-0028) |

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
| | `kind` | TEXT | Sí | `s3` o `sftp`. Vacío sin destino |
| | `host`, `path` | TEXT | Sí | Su servidor, y su *bucket* o su carpeta. Nunca los datos de acceso |
| `remote_backup` | `id` | TEXT | No | Las copias enteras que hay en el destino, según la última vez que se miró. Guardar el destino las borra todas |
| `remote_deletion` | `name` | TEXT | No | Lo que la rotación quitó y falta quitar en el destino (`OPS-R006`) |
| `heartbeat` | `service` | TEXT | No | Clave. Hoy solo `copias` |
| | `beat_at` | TEXT | No | UTC. Su último latido (`SYS-R003`) |

Los encargos `done` y `failed` se borran a los 30 días: no llevan datos de nadie.

Lo apuntado de una restauración solo avanza: guardar el encargo al terminar no lo borra.

## Encargos

- Se atienden de uno en uno, por orden de llegada (`OPS-R010`). Excepción: la diaria no la pide nadie.
  A su hora se apunta sola, ya en curso, y va antes que lo que esté esperando.
- Un encargo `restore` no entra si hay otro `pending` o `running`: `conflict`.
- Al arrancar, un encargo `running` pasa a `failed` con `interrupted`, salvo `restore`, que sigue los
  pasos de [`ops_spec.md`](ops_spec.md#restaurar-paso-a-paso).
- `upload`: `copias` lo pone a la cola en cada vuelta en que toca. Toca con destino y clave, si la copia
  más nueva del servidor es posterior a la última subida buena, ningún intento ha fallado en la última
  hora y no hay otro `upload` pendiente o en curso. Así sube tras cada copia nueva, también una hecha a
  mano, y si falla se repite a la hora (`OPS-R012`). Un destino recién conectado no tiene ninguna
  subida: en cuanto hay una copia, le toca. «Subir ahora» lo pide sin esperar. Una traída no cuenta,
  ni se sube: sus datos ya están allí, con el nombre que tenían.
- Al terminar, `upload` mira qué copias hay allí. Luego apunta la hora, la huella de la clave y esa
  lista, o el motivo del fallo, solo si el destino sigue siendo el mismo: uno desconectado mientras
  subía no vuelve. Si sube pero no puede mirar, falla, y a la hora no se vuelve a enviar nada.
- `backup` hace una copia `manual` y rota después.
- `fetch` trae del destino la copia `backup_id`, sin los contenidos que ya hay en el servidor: lee su
  lista, comprueba que cabe la copia entera con su margen (`OPS-R004`) y la deja como copia
  `from_drive`, con la fecha de cuando se trae. Al terminar, `backup_id` es el de la copia traída. Si
  falta algo, algo no es lo que dice su nombre o su base de datos no está sana, falla con `damaged`, y
  no queda nada a medias (`OPS-R003`). Lo que llegó a guardarse lo quita la rotación.
- `connect` prueba los datos de `destino-nuevo.json` y mira qué copias hay allí: subir también lo
  necesita, y si no puede, falla y el destino de antes sigue (`OPS-R015`). Lo que tenía alguno antes
  se ve en cuanto se conecta. Si ya no están, porque se desconectó mientras esperaba, falla con
  `not_connected`. Si `copias` se para a mitad, queda `interrupted` y se borran.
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
| `not_connected` | No hay destino |
| `remote_unauthorized` | El destino no acepta los datos de acceso |
| `remote_not_found` | En el destino no está el *bucket* o la carpeta, o no se puede escribir en ellos |
| `remote_host_changed` | La huella del servidor SFTP no es la que se guardó |
| `remote_full` | El destino está lleno |
| `remote_unreachable` | No se llega al destino: sin internet, o el servidor no responde |
| `wrong_key` | El fichero o la copia del destino no se abre con esta clave |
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
| `PUT /api/v1/backup-destination` | Conectar un destino, o cambiarlo |
| `DELETE /api/v1/backup-destination` | Desconectarlo |
| `POST /api/v1/backup-uploads` | Subir al destino ahora |
| `POST /api/v1/remote-backups/{backup_id}/fetches` | Traer una copia del destino al servidor |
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
    "kind": "s3",
    "host": "s3.eu-central-003.backblazeb2.com",
    "path": "copias-del-taller",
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
- `destination.kind`, `host` y `path`: el destino conectado, o `null` sin él. `path` es el *bucket* o la
  carpeta. Uno que se está probando no sale aquí, sino en `requests`, como encargo `connect`.
- `destination.remote_backups`: las copias enteras que hay en el destino, la más reciente primero,
  según la última vez que se miró: al conectarlo y tras cada subida buena. Vacía sin destino, y
  también si la clave ha cambiado: lo de allí no se abre con la nueva (AC-111).
- Nunca lleva los datos de acceso del destino ni la clave (`SEC-R015`, `OPS-R007`).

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
- `in_drive`: está también en el destino, según su última lista. Falso si la clave ha cambiado. El
  nombre viene de cuando el destino era Drive, y no cambia (ADR-0025).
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

Conecta un destino, o lo cambia por otro (ADR-0025). Uno S3:

```json
{ "kind": "s3", "endpoint": "https://s3.eu-central-003.backblazeb2.com", "region": "",
  "bucket": "copias-del-taller", "access_key_id": "…", "secret_access_key": "…" }
```

Uno SFTP:

```json
{ "kind": "sftp", "host": "u123456.your-storagebox.de", "port": 23, "user": "u123456",
  "password": "…", "folder": "open-garage", "host_key": "lo que imprime ssh-keyscan" }
```

| Campo | Regla |
|---|---|
| `kind` | `s3` o `sftp` |
| `endpoint` | `https://` y el nombre del servidor, con su puerto si hace falta. Nada más: ni ruta, ni usuario |
| `region` | Vacía, o letras minúsculas, cifras y guiones, hasta 32 |
| `bucket` | De 3 a 63 letras minúsculas, cifras, puntos y guiones. Empieza y acaba con letra o cifra |
| `access_key_id`, `secret_access_key` | De 1 a 256 caracteres, sin espacios |
| `host` | El nombre del servidor o su IP, sin espacios ni usuario |
| `port` | De 1 a 65535. 22 si no se dice |
| `user` | De 1 a 128 caracteres, sin espacios |
| `password` | De 1 a 256 caracteres |
| `folder` | Vacía, o una ruta relativa, sin `..` ni `\`, hasta 200 caracteres. Dentro va `open-garage-exportaciones/` |
| `host_key` | Lo que imprime `ssh-keyscan` para ese servidor y ese puerto: al menos una línea con una clave de un tipo que rclone acepta. Las que empiezan por `#` no cuentan |

- Ningún campo admite saltos de línea ni caracteres de control, salvo `host_key`, que lleva una clave por
  línea. Un campo que no es de su tipo se rechaza.
- Un error dice qué campo y por qué, y nunca repite lo escrito: puede ser un secreto.

Guarda los datos en `secretos/destino-nuevo.json` y deja un encargo `connect`. `copias` crea la carpeta
en el destino, escribe, lee y borra en ella un fichero de prueba, cifrado como todo lo demás, y mira qué
copias hay. Si va, los datos nuevos sustituyen a los que había, de una vez, y el estado dice el destino
nuevo. Queda `backup.destination_connected`. Si falla, los datos nuevos se borran, el destino que había
sigue igual y el encargo dice el motivo (`OPS-R015`).

| Código | `error.code` | Cuándo |
|---|---|---|
| 202 | — | Encargo `connect` |
| 409 | `conflict` | Falta la clave, o ya hay un destino probándose |
| 422 | `validation_error` | Un campo que no vale, en `body.<campo>` |

### `DELETE /api/v1/backup-destination`

Borra los datos de acceso: los del destino y los de uno que se esté probando. No borra nada en el
destino. Queda `backup.destination_disconnected`. **204**, también si no había destino.

### `POST /api/v1/backup-uploads`

**202**: encargo `upload`. **409** `conflict` sin destino o sin clave.

### `POST /api/v1/remote-backups/{backup_id}/fetches`

**202**: encargo `fetch`, con el `<id>` que la copia tiene allí en `backup_id`. **404** si no está en
la última lista que se vio del destino, o si la clave ha cambiado desde entonces (AC-111). **409** como
`backup-uploads`.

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

## El destino con rclone

- Los datos de acceso viven en `./data/secretos/destino.json`, y los de un destino que se está probando,
  en `destino-nuevo.json`. Los dos con permisos `0600`, escritos al lado y puestos en su sitio de una
  vez. Los escribe la API. `copias` solo pone el nuevo en el sitio del que había, o lo borra.
  `secretos/` no entra en las copias (`OPS-R007`).
- rclone no lee ningún fichero de configuración: le llega en el entorno (`RCLONE_CONFIG_<REMOTO>_…`),
  como la clave al exportar. Lo que rclone quiere ofuscado, la contraseña de SFTP y la clave, pasa antes
  por `rclone obscure`, por su entrada. rclone no recibe nada más de `.env`.
- S3: `type = s3`, `provider = Other`, `endpoint`, `region` si la hay, `access_key_id`,
  `secret_access_key` y `no_check_bucket = true`: la aplicación no crea *buckets*, y una clave limitada a
  su *bucket* no podría.
- SFTP: `type = sftp`, `host`, `port`, `user`, `pass`, `shell_type = none`, para que rclone no ejecute
  órdenes en el servidor, y `known_hosts_file`, con la huella, que `copias` escribe en `secretos/`. Si la
  huella no coincide, rclone se para antes de enviar la contraseña.
- Y `host_key_algorithms`: los tipos de las claves de la huella, en su orden; de una `ssh-rsa`,
  `rsa-sha2-512` y `rsa-sha2-256`. Si puede elegir, rclone prefiere una ECDSA a una ED25519, y si el
  servidor tiene las dos y solo se pegó la ED25519, la daría por cambiada. Si el servidor no tiene
  ninguna clave de esos tipos, rclone dice `no common algorithm for host key`: `remote_host_changed`.
- rclone trabaja en `secretos/rclone/`: su casa y la huella. Se vacía antes y después de cada vez.
- Se rinde pronto si no llega: `--contimeout 15s`, `--timeout 60s` y `--low-level-retries 2`.
- Encima, un remoto `crypt` con `filename_encryption = standard`, `directory_name_encryption = true`,
  `password` = la clave y sin `password2`.
- Carpeta: `open-garage-exportaciones/<huella>/`, dentro del *bucket* o de la carpeta del SFTP, con los 8
  primeros caracteres de `key_fingerprint`. Con otra clave se empieza en otra carpeta, y la de antes no
  se toca. El `crypt` la lleva con la barra final: sin ella, si rclone no llega al S3, da la carpeta por
  un fichero y el motivo de verdad se pierde.
- Allí queda como en el servidor: `copias/<id>/base.db`, `copias/<id>/lista.json` y
  `ficheros/ab/cd/<sha256>`, con los nombres cifrados.
- Se sube con `rclone copy --ignore-existing` desde `BACKUP_TARGET_PATH` a la raíz del `crypt`, que
  lleva la barra final, y con filtros: nada más que `copias/` y `ficheros/` (`OPS-R006`). Lo que ya
  está no se vuelve a enviar: una copia, o un contenido, no cambian. En tres pasos: los contenidos,
  cada `base.db` y al final cada `lista.json`. Una copia allí está entera cuando tiene su lista.
- Una subida se rinde a las 12 horas. Probar un destino, a los 5 minutos.
- Después se mira qué hay allí y se borra cada nombre de `remote_deletion` que no vuelve a estar en el
  servidor: el `<id>` de una copia es su `lista.json` y su `base.db`, y un `sha256`, su contenido. Van
  en una lista, con `rclone delete --files-from-raw`. Un nombre que ya no estaba no falla. En SFTP, si
  se borró una copia, `rclone rmdirs` quita su carpeta vacía. Luego se quitan de la tabla. Si la subida
  falla, se quedan para la siguiente.
- Un contenido que usa una copia que está allí y no en el servidor, ni se va a borrar, no se borra: se
  lee su `lista.json`, solo si hay contenidos que borrar, y se quita de la tabla, porque esa copia la
  aplicación no la borra nunca (`OPS-R006`). Si la lista de una de esas copias no se puede leer
  (`damaged` o `remote_not_found`), esa vez no se borra allí ningún contenido, y se quedan en la tabla;
  las copias sí se borran. Otro fallo al leerla hace fallar la subida.
- La rotación apunta en `remote_deletion` lo que va a borrar, antes de borrarlo, aunque no haya
  destino: si luego se conecta el mismo, también allí se borra lo que rotó. Si no se puede apuntar, no
  se borra.
- Qué hay allí se mira con `rclone lsf -R --files-only` desde la raíz del `crypt`, solo
  `copias/*/lista.json`: una copia sin su lista no está entera, y una carpeta con otro nombre no es
  una copia. rclone no entra en `ficheros/`. Si allí aún no hay nada, no hay ninguna. Lo que se
  guarda es esa lista sin las copias que se acaban de borrar.
- La lista de una copia de allí se lee con `rclone cat`, desde la raíz del `crypt` y con el filtro de
  su `copias/<id>/lista.json`. Si no está, rclone no da nada: `remote_not_found`. Si no se entiende, o
  es la de otra copia, `damaged`.
- Una copia se trae con `rclone copy` desde la raíz del `crypt` a `haciendose/traer-<uuid>/`, en
  `BACKUP_TARGET_PATH`, con `--files-from-raw`: su `base.db` y los contenidos que faltan. Si se corta,
  se borra al arrancar `copias`. rclone se salta sin avisar lo que no está: cada contenido se comprueba
  por su `sha256` al guardarlo. Al traer, «no space left» es `storage_full`: lo que se llena es el
  disco del servidor.
- Una traída, `copias/*-drive/`, no se sube: los pasos de `base.db` y de `lista.json` la dejan fuera.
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
    def unused_files(self) -> Collection[str]: ...  # sha256 que no usa ninguna; nunca a mitad de copia
    def remove_files(self, contents: Collection[str]) -> None: ...  # no falla si ya no estaba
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


@dataclass(frozen=True)
class RemotePlace:
    kind: DestinationKind  # s3 o sftp
    host: str
    path: str  # el bucket o la carpeta


class RemoteMirror(Protocol):
    """El destino, cifrado: S3 o SFTP. Detrás está rclone (ARCH-R003)."""

    # Escribe, lee y borra en `folder` un fichero de prueba cifrado. Probar antes de sustituir
    # (OPS-R015) lo hace el caso de uso: try_out, y si va, promote_new y el estado.
    def try_out(self, settings: S3Settings | SftpSettings, folder: str) -> None: ...


class RemoteBackups(Protocol):
    """Las copias en el destino, cifradas, en `folder`. Detrás está rclone (ARCH-R003)."""

    def upload(self, settings: S3Settings | SftpSettings, folder: str) -> None: ...  # lo que falte
    # Cada nombre, el id de una copia o el sha256 de un contenido. No falla si ya no estaba.
    def delete(self, settings: S3Settings | SftpSettings, folder: str, names: Collection[str]) -> None: ...
    # Las enteras, las que tienen su lista, la más reciente primero. Ninguna si allí no hay nada.
    def list_backups(self, settings: S3Settings | SftpSettings, folder: str) -> Sequence[str]: ...
    # La lista de una copia de allí. REMOTE_NOT_FOUND si no está; DAMAGED si no se entiende o es de otra.
    def manifest(self, settings: S3Settings | SftpSettings, folder: str, backup_id: str) -> Manifest: ...
    # Su base de datos a into.database y esos contenidos, por su sha256, a into. DAMAGED si falta algo
    # o si un contenido no es el que dice su nombre.
    def fetch(
        self, settings: S3Settings | SftpSettings, folder: str, backup_id: str,
        contents: Collection[str], into: PendingBackup,
    ) -> None: ...


class DestinationSettings(Protocol):
    """secretos/: los datos de acceso del destino. Ninguna respuesta los lleva (OPS-R007).

    S3Settings y SftpSettings llevan los campos de `PUT /api/v1/backup-destination`, ya comprobados.
    """

    def save_new(self, settings: S3Settings | SftpSettings) -> None: ...  # destino-nuevo.json
    def new(self) -> S3Settings | SftpSettings | None: ...  # comprobados otra vez al leerlos
    def current(self) -> S3Settings | SftpSettings | None: ...  # destino.json, igual
    def promote_new(self) -> bool: ...  # pasa a destino.json, de una vez; falso si ya no estaba
    def discard_new(self) -> None: ...  # si falla la prueba, o no se pudo dejar el encargo
    def remove(self) -> None: ...  # el que hay y el que se prueba

# Hay uno probándose mientras su encargo `connect` está `pending` o `running`: 409 a otro.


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
    def save_destination(self, destination: Destination) -> None: ...  # y olvida lo visto allí
    # Solo si el destino sigue siendo `place`: uno desconectado mientras subía no vuelve.
    def record_upload(self, place: RemotePlace, key_fingerprint: str, at: datetime) -> None: ...
    def record_upload_failure(self, place: RemotePlace, reason: FailureReason, at: datetime) -> None: ...
    def record_remote_backups(self, place: RemotePlace, backup_ids: Collection[str]) -> None: ...
    def remote_backups(self) -> Sequence[str]: ...  # la más reciente primero
    def add_remote_deletions(self, names: Collection[str]) -> None: ...  # una vez cada uno
    def remote_deletions(self) -> Sequence[str]: ...
    def forget_remote_deletions(self, names: Collection[str]) -> None: ...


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
- Arriba, el estado: la última copia y la próxima, el espacio libre, si hay clave, el destino y el
  último fallo, con su texto. Debajo, «Hacer una copia ahora».
- La lista de copias, con su fecha, su origen, su tamaño y si está también en el destino, «también
  fuera». En cada una, «Exportar» y «Restaurar». Mientras haya una exportación pedida, «Exportar» no se
  puede pulsar: otra la sustituiría.
- «Exportación»: la última, con su copia, su tamaño y hasta cuándo se descarga. «Descargar» es un enlace
  al fichero: el navegador lo guarda directamente en el disco. Leído por la web, uno de muchos GB no
  cabría en su memoria.
- «Restaurar» abre una ventana que dice que se sustituyen los datos de **todos** los talleres, pide la
  contraseña y la fecha, y no deja pegar en la fecha.
- «Fuera del servidor», el destino. Sin él, «Conectar un destino»: una ventana para elegir S3 o SFTP y
  escribir sus datos, con un enlace al manual de administración, que cuenta cómo darse de alta en un
  servicio. Se envían solo los del tipo elegido, sin los espacios de los extremos, salvo la contraseña.
  La web solo comprueba antes que el puerto vaya en cifras; lo demás lo dice la API junto a cada campo.
  Con él, dónde está (su tipo, su servidor y su *bucket* o su carpeta), la última subida y, si el último
  intento falló después, cuándo y por qué; «Subir ahora», que no se puede pulsar con otra subida pedida;
  «Cambiar», que abre la misma ventana vacía; mientras se prueba uno, ni esta ni «Conectar un destino»
  se pueden pulsar; «Desconectar», que pregunta antes (`WEB-R009`): allí no se borra nada, pero los
  datos de acceso solo vuelven escribiéndolos otra vez; y las copias que hay allí, con «Traer al
  servidor», que no se puede pulsar en una ya pedida. Cada una sale con la fecha y el origen que lleva
  en su nombre, en la hora del dispositivo, y una con un nombre que la web no entiende, tal cual. Con la
  clave cambiada, dice por qué no se ven (AC-111). El secreto de S3 y la contraseña de SFTP se escriben
  como una contraseña, el navegador no rellena ningún campo, y el formulario se vacía al enviarlo.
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
| `backup.fetched` | Al traer una copia del destino |
| `backup.restored` | Al terminar una restauración, en la base ya restaurada (`OPS-R014`) |
| `backup.destination_connected` / `backup.destination_disconnected` | Al conectar o cambiar el destino, y al desconectarlo |

Sin nombres de documentos ni datos de talleres: solo quién, cuándo y qué copia. Del destino, su tipo y
su servidor, nunca sus datos de acceso: `target_id` es `s3:<servidor>` o `sftp:<servidor>`, y
`sin-destino` al desconectar cuando no había ninguno. `backup.fetched` lleva el `<id>` que la copia
tenía en el destino.

## Eventos

Ninguno. La API y `copias` se hablan por `estado.db` (`ARCH-R004`).
