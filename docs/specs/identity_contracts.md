# Contratos — `identity`

> **Fuente de verdad** (`API-R001`). Añadir es posible; cambiar o quitar, no.

## Común a toda la API

Este es el primer módulo con rutas propias, así que fija lo que seguirán los demás.

- **Sesión.** La exigen todas las rutas salvo `POST /api/v1/sessions`, `GET /health` y
  `GET /health/ready`. En desarrollo, también están abiertas `/api/docs` y
  `/api/openapi.json`.
- **El nombre y el logo** también se leen sin sesión (ADR-0026): `GET /api/v1/installation`,
  `GET /api/v1/installation/logo` y `GET /api/v1/installation/icon`. Con ellas, en producción hay
  seis rutas abiertas.
- **Cuerpos.** Un campo que no esté en el contrato se rechaza con 422. Así nadie puede colar
  un `workshop_id` (`WKS-R002`). Un campo opcional se puede omitir, pero no enviar como
  `null`, salvo que su ruta diga otra cosa. Un cuerpo que no es JSON se rechaza aunque no
  haya sesión, porque se lee antes de comprobarla.
- **Fechas.** En UTC, con formato ISO 8601.
- **Esquema OpenAPI** (`API-R001`). Está congelado en `backend/tests/contract/openapi.json`.
  Si cambia, falla `test_openapi.py`. Para aceptar el cambio se borra ese fichero, se ejecuta
  la prueba, que lo vuelve a crear, y se revisa la diferencia.
- **Paginación** (`API-R004`). Parámetros `limit`, de 1 a 100 y 50 por defecto, y `offset`,
  de 0 a 1.000.000 y 0 por defecto. Toda colección responde así:

```json
{ "items": [], "total": 0, "limit": 50, "offset": 0 }
```

### Códigos de error nuevos

Se suman a los de `cimientos_contracts.md`.

| `error.code` | HTTP | Cuándo |
|---|---|---|
| `unauthenticated` | 401 | No hay sesión, ha caducado o se ha cerrado. La respuesta borra la cookie |
| `invalid_credentials` | 401 | Acceso fallido, por cualquier motivo |
| `password_change_required` | 403 | La contraseña temporal sigue sin cambiarse |
| `too_many_attempts` | 429 | Hay que esperar. Los segundos van en `details.retry_after_seconds` y en la cabecera `Retry-After` |

## Endpoints HTTP

| Ruta | Quién |
|---|---|
| `POST /api/v1/sessions` | Cualquiera |
| `GET /api/v1/sessions/current` | Cualquier sesión \* |
| `DELETE /api/v1/sessions/current` | Cualquier sesión \* |
| `PUT /api/v1/accounts/me/password` | Cualquier sesión \* |
| `GET /api/v1/accounts` | `owner`, `admin` |
| `POST /api/v1/accounts` | `owner`, `admin` |
| `PATCH /api/v1/accounts/{account_id}` | `owner`, `admin` |
| `POST /api/v1/accounts/{account_id}/password-resets` | `owner`, `admin` |
| `GET /api/v1/workshops` | `admin` |
| `POST /api/v1/workshops` | `admin` |
| `GET /api/v1/workshops/{workshop_id}` | `admin` |
| `PATCH /api/v1/workshops/{workshop_id}` | `admin` |
| `GET /api/v1/workshops/{workshop_id}/owners` | `admin` |
| `GET /api/v1/installation` | Cualquiera |
| `GET /api/v1/installation/logo` | Cualquiera |
| `GET /api/v1/installation/icon` | Cualquiera |
| `PATCH /api/v1/installation` | `admin` |
| `PUT /api/v1/installation/logo` | `admin` |
| `DELETE /api/v1/installation/logo` | `admin` |

\* También con la contraseña temporal sin cambiar.

- Con un rol que no figura en la tabla se responde 403 `permission_denied`.
- Todas las respuestas llevan `Cache-Control: no-store`: algunas contienen una contraseña
  temporal.
- Las imágenes del logo son la excepción: el navegador las guarda (ver su ruta).
- En las rutas de talleres, `{workshop_id}` indica qué taller se administra. Nunca da acceso
  a sus datos privados: solo a su nombre, su estado y sus responsables.

### Objetos comunes

**Cuenta**

```json
{
  "id": "5f0c8a52-6a0e-4c3e-9b57-2f1f3c1d7a10",
  "username": "lola",
  "role": "user",
  "is_active": true,
  "must_change_password": true,
  "created_at": "2026-12-22T10:00:00Z"
}
```

**Taller**

```json
{
  "id": "0d3b7c1e-93a4-4f0e-8a55-6b1f0c9e2d47",
  "name": "Taller Sur",
  "is_active": true,
  "created_at": "2026-12-22T10:00:00Z"
}
```

**Contraseña temporal.** Dieciséis letras minúsculas y números en grupos de cuatro, sin los
que se confunden (`0` y `o`; `1`, `i` y `l`), porque se copiará de un mensaje o se dictará.

```json
{
  "temporary_password": "k7mf-q2xr-9hdt-w4pb",
  "temporary_password_expires_at": "2026-12-29T10:00:00Z"
}
```

**Instalación.** El nombre de la aplicación y, si tiene logo, dónde están el logo y su icono. Sin
logo, `logo_url` e `icon_url` valen `null`.

```json
{
  "name": "Open Garage",
  "logo_url": "/api/v1/installation/logo?v=9c1f0a7e",
  "icon_url": "/api/v1/installation/icon?v=9c1f0a7e"
}
```

### `POST /api/v1/sessions`

Entrar.

```json
{ "username": "paco", "password": "una frase larga inventada" }
```

**201**, con la cookie de sesión y este cuerpo:

```json
{
  "account": { "id": "9a1e6f0b-2c55-4d0c-8e21-7d4b3a5c6f18", "username": "paco", "role": "owner" },
  "workshop": { "id": "0d3b7c1e-93a4-4f0e-8a55-6b1f0c9e2d47", "name": "Taller Sur" },
  "must_change_password": false
}
```

La cookie se llama `session` y lleva `HttpOnly`, `SameSite=Lax`, `Path=/`, `Max-Age` de 30
días y, según `SESSION_COOKIE_SECURE`, `Secure`.

| Código | `error.code` | Cuándo |
|---|---|---|
| 401 | `invalid_credentials` | Usuario inexistente, contraseña incorrecta, cuenta o taller desactivados, o contraseña temporal caducada |
| 422 | `validation_error` | Falta un campo, sobra alguno o pasa de 512 caracteres. No cuenta como acceso fallido |
| 429 | `too_many_attempts` | Hay que esperar, aunque la contraseña sea correcta |

- El intento se anota **antes** de comprobar la contraseña, para que varios a la vez no se
  salten el límite. Si acierta, la cuenta de fallos vuelve a cero.
- Los intentos hechos durante la espera no la alargan.
- Si el usuario no existe, se comprueba una contraseña ficticia: la respuesta tarda lo mismo.
- Si el navegador traía otra sesión, se cierra.

### `GET /api/v1/sessions/current`

Quién soy. **200**, con el mismo cuerpo que al entrar.

La sesión se prolonga con el uso. Se anota como mucho una vez al día, para no escribir en
cada petición, y entonces la respuesta vuelve a enviar la cookie. Esto vale para cualquier
ruta, no solo para esta, y también si responde con un error.

### `DELETE /api/v1/sessions/current`

Salir. **204**. Borra la sesión y la cookie.

### `PUT /api/v1/accounts/me/password`

Cambiar mi contraseña, también la temporal.

```json
{ "current_password": "k7mf-q2xr-9hdt-w4pb", "new_password": "otra frase larga inventada" }
```

**204**. Cierra las demás sesiones y renueva la de este navegador, con otro identificador.

| Código | `error.code` | Cuándo |
|---|---|---|
| 422 | `validation_error` | La actual no es correcta o la nueva no vale. `details.fields` dice cuál: `body.current_password` o `body.new_password` |
| 429 | `too_many_attempts` | Los fallos con la contraseña actual cuentan como accesos fallidos |

### `GET /api/v1/accounts`

Cuentas de mi taller, por orden de nombre. **200**, colección de cuentas.

### `POST /api/v1/accounts`

Crear una cuenta en mi taller.

```json
{ "username": "lola", "role": "user" }
```

`role` admite `user`, por defecto, y `owner`.

**201**: `account`, `temporary_password` y `temporary_password_expires_at`.

| Código | `error.code` | Cuándo |
|---|---|---|
| 409 | `conflict` | El nombre está ocupado. No se dice en qué taller |
| 422 | `validation_error` | Nombre no válido, o un rol que no se admite |

### `PATCH /api/v1/accounts/{account_id}`

Desactivar o reactivar una cuenta de mi taller.

```json
{ "is_active": false }
```

**200**: la cuenta, también si ya estaba así.

| Código | `error.code` | Cuándo |
|---|---|---|
| 403 | `permission_denied` | Es la propia cuenta o una `admin` |
| 404 | `not_found` | No existe o es de otro taller |

### `POST /api/v1/accounts/{account_id}/password-resets`

Restablecer la contraseña de otra persona. Sin cuerpo.

**201**: `temporary_password` y `temporary_password_expires_at`. También anula la espera por
accesos fallidos. No reactiva una cuenta desactivada.

| Código | `error.code` | Cuándo |
|---|---|---|
| 403 | `permission_denied` | Es la propia cuenta o una `admin` |
| 404 | `not_found` | No existe o es de otro taller. El `admin` sí llega a los `owner` de otros talleres |

### `GET /api/v1/workshops`

Talleres, por orden de nombre. **200**, colección de talleres.

### `POST /api/v1/workshops`

Crear un taller con su primer responsable.

```json
{ "name": "Taller Sur", "owner_username": "paco" }
```

**201**: `workshop`, `owner` (una cuenta), `temporary_password` y
`temporary_password_expires_at`.

| Código | `error.code` | Cuándo |
|---|---|---|
| 409 | `conflict` | El nombre del taller o el de usuario están ocupados |
| 422 | `validation_error` | Alguno de los dos no es válido |

`details.fields` dice cuál: `body.name` o `body.owner_username`.

### `GET /api/v1/workshops/{workshop_id}`

Consultar un taller. **200**: el taller, igual que en la lista. No dice nada de lo que guarda
(`WKS-R005`). Si no existe, 404 `not_found`.

### `PATCH /api/v1/workshops/{workshop_id}`

Renombrar, desactivar o reactivar. Admite uno de los dos campos o ambos.

```json
{ "name": "Taller Sur", "is_active": false }
```

**200**: el taller, también si ya estaba así.

| Código | `error.code` | Cuándo |
|---|---|---|
| 404 | `not_found` | No existe |
| 409 | `conflict` | El nombre está ocupado, o el `admin` intenta desactivar su propio taller |
| 422 | `validation_error` | No se indica ningún cambio, o el nombre no es válido |

### `GET /api/v1/workshops/{workshop_id}/owners`

Responsables de un taller, para poder restablecer su contraseña. **200**, colección de
cuentas `owner`. No incluye las `user`. Si el taller no existe, 404 `not_found`.

### `GET /api/v1/installation`

El nombre de la aplicación y su logo. **200**: la instalación. No exige sesión (`IDN-R018`): la web
lo pide al abrirse, antes de entrar.

### `PATCH /api/v1/installation`

Cambiar el nombre de la aplicación.

```json
{ "name": "Talleres Ruiz" }
```

**200**: la instalación, también si ya se llamaba así. Si cambia, queda anotado en `audit_log` como
`installation.renamed`.

| Código | `error.code` | Cuándo |
|---|---|---|
| 422 | `validation_error` | Falta el nombre o no es válido. `details.fields`: `body.name` |

### `GET /api/v1/installation/logo` y `GET /api/v1/installation/icon`

**200** con la imagen. **404** `not_found` si no hay logo. No exigen sesión (`IDN-R018`).

| Cabecera | Valor |
|---|---|
| `Content-Type` | `image/png`, siempre |
| `Content-Disposition` | `inline`, sin nombre |
| `Content-Security-Policy` | `default-src 'none'` (`SEC-R010`) |
| `Cache-Control` | `public, max-age=31536000, immutable`. El navegador no la vuelve a pedir |

- El logo conserva su forma. El icono es un cuadrado del lado mayor del logo, con el logo entero en el
  centro y transparente alrededor.
- Se piden con las direcciones de `logo_url` e `icon_url`. `v` no lo comprueba nadie: cambia con cada
  logo nuevo, para que el navegador no enseñe el anterior.

### `PUT /api/v1/installation/logo`

Pone el logo, o sustituye al que hay. El cuerpo es la propia imagen, con `Content-Type: image/png`. No
es un formulario ni JSON.

**200**: la instalación, con sus direcciones nuevas. Queda anotado en `audit_log` como
`installation.logo_set`.

| Código | `error.code` | Cuándo | `details` |
|---|---|---|---|
| 413 | `file_too_large` | Pasa de 1 MB | `max_upload_mb`: 1 |
| 422 | `validation_error` | No es un PNG que se pueda abrir, lleva más de una imagen o algún lado pasa de 512 px | `fields`: `body` |
| 507 | `storage_full` | No queda espacio | |

- La sesión y el rol se comprueban antes de leer la imagen.
- El tamaño se lee en la cabecera del PNG, antes de abrirlo entero (`IDN-R019`).
- nginx responde 413 sin este formato si se pasa de 1 MB, como en las demás rutas.
- Si falla, sigue el logo que había. Si sale bien, los ficheros del anterior se borran.

### `DELETE /api/v1/installation/logo`

Quita el logo y lo borra para siempre, con su icono. Sin cuerpo. **204**, también si no había. Si
había, queda anotado en `audit_log` como `installation.logo_removed`.

## Lo que usan los demás módulos

`shared/principal.py`

```python
class Role(StrEnum):
    ADMIN = "admin"
    OWNER = "owner"
    USER = "user"


@dataclass(frozen=True)
class Principal:
    """Quien hace la peticion. Sale siempre de la sesion (WKS-R002)."""

    account_id: str
    workshop_id: str
    role: Role

    def require_role(self, *roles: Role) -> None: ...  # PermissionDeniedError
```

`platform/auth.py`

| Dependencia de FastAPI | Qué da |
|---|---|
| `current_principal` | El `Principal` de la petición. Si la ruta no exige sesión, falla |
| `require_role(*roles)` | Lo mismo, o 403 si su rol no está en la lista |

`create_app` cuelga las rutas de todos los módulos de `protected_router`, que exige sesión y
contraseña definitiva (`IDN-R012`). Un módulo no tiene que acordarse de protegerlas.

`contexts/identity/application/access.py`, que `container.py` pasa a quien lo necesita (`ARCH-R002`)

| Caso de uso | Qué hace |
|---|---|
| `Access.confirm_password(actor, password)` | Si la contraseña es la de quien lo pide. Cuenta como un intento de entrar: tras demasiados fallos, `TooManyAttemptsError` (`SEC-R004`). Acertar borra los fallos, como al entrar. Lo usa `ops` para restaurar (`OPS-R008`) |
| `Access.close_all_sessions()` | Cierra las sesiones de todas las cuentas, de todos los talleres. Lo usa `ops` tras restaurar una copia: las sesiones que guardaba volverían a valer (`OPS-R009`) |

`platform/http.py`

| Pieza | Qué hace |
|---|---|
| `API_PREFIX` | `/api/v1`. Cada módulo lo pone en su propio router: si se añadiera al colgarlo, el registro de peticiones lo perdería |
| `ERROR_RESPONSES` | El formato de error, para que cada router lo publique en el esquema OpenAPI |
| `fields_in_body` | Traduce los nombres de campo del dominio a los del cuerpo de la petición |
| `RequestedPage` | La página que pide quien consulta una colección, con `limit` y `offset` ya comprobados |
| `collection` | La respuesta de una colección, a partir de lo que devuelve el repositorio |

`shared/audit.py`

```python
@dataclass(frozen=True)
class AuditEntry:
    action: str
    target_id: str
    actor_account_id: str | None  # None: comando del servidor
    workshop_id: str | None  # None: accion comun a toda la instalacion
    occurred_at: datetime


class AuditLog(Protocol):
    def record(self, entry: AuditEntry) -> None: ...
```

La tabla y su adaptador viven en `platform/`. Solo se guardan identificadores: nunca nombres
ni valores anteriores. No hay método para modificar ni borrar. Lo que no cambia nada no se
anota.

Acciones de este módulo: `workshop.created`, `workshop.renamed`, `workshop.deactivated`,
`workshop.reactivated`, `account.created`, `account.deactivated`, `account.reactivated`,
`account.password_reset` y `account.made_admin`.

`shared/pagination.py`

```python
@dataclass(frozen=True)
class Page:
    limit: int = 50  # de 1 a 100; si no, ValidationError
    offset: int = 0  # de 0 a 1.000.000; si no, ValidationError


@dataclass(frozen=True)
class PagedResult[T]:
    items: Sequence[T]
    total: int
```

`shared/clock.py`

```python
Clock = Callable[[], datetime]


def utc_now() -> datetime: ...
```

Un caso de uso recibe el reloj al construirse. Así las pruebas pueden adelantar la hora.

`platform/db.py`

| Pieza | Qué hace |
|---|---|
| `Base` | Raíz de las tablas. Una columna `datetime` se guarda en UTC y se lee con su zona horaria. Una fecha sin zona se rechaza |
| `unit_of_work` | Transacción de escritura. Fuera de ella, SQLite rechaza cualquier cambio. Reserva la escritura al empezar: lo que se lee dentro no lo cambia nadie hasta que termina. No se anida |
| `fetch_page` | Las filas de una página y el total |

## Puertos

```python
@dataclass(frozen=True)
class ActiveSession:
    session: Session
    account: Account
    workshop: Workshop

    @property
    def principal(self) -> Principal: ...


class WorkshopRepository(Protocol):
    def add(self, workshop: Workshop) -> None: ...
    def update(self, workshop: Workshop) -> None: ...
    def get(self, workshop_id: str) -> Workshop | None: ...
    def list_page(self, page: Page) -> PagedResult[Workshop]: ...


class AccountRepository(Protocol):
    def add(self, account: Account) -> None: ...
    def update(self, account: Account) -> None: ...
    def get(self, workshop_id: str, account_id: str) -> Account | None: ...
    def list_page(
        self, workshop_id: str, page: Page, role: Role | None = None
    ) -> PagedResult[Account]: ...
    def find_by_username(self, username: str) -> Account | None: ...
    def find_owner(self, account_id: str) -> Account | None: ...


class SessionRepository(Protocol):
    def add(self, session: Session) -> None: ...
    def find_active(self, token_hash: str, now: datetime) -> ActiveSession | None: ...
    def extend(self, token_hash: str, expires_at: datetime) -> None: ...
    def delete(self, token_hash: str) -> None: ...
    def delete_by_account(self, account_id: str, except_hash: str | None = None) -> None: ...
    def delete_by_workshop(self, workshop_id: str) -> None: ...
    def delete_expired(self, now: datetime) -> None: ...


class LoginAttemptsRepository(Protocol):
    def get(self, username_hash: str) -> LoginAttempts | None: ...
    def save(self, attempts: LoginAttempts) -> None: ...
    def delete(self, username_hash: str) -> None: ...
    def delete_older_than(self, limit: datetime) -> None: ...


class PasswordHasher(Protocol):
    def hash(self, password: str) -> str: ...
    def verify(self, password_hash: str, password: str) -> bool: ...
    def needs_rehash(self, password_hash: str) -> bool: ...


class InstallationRepository(Protocol):
    def get(self) -> Installation: ...
    def update(self, installation: Installation) -> None: ...


class LogoFiles(Protocol):
    def save(self, content: bytes) -> SavedLogo: ...
    def locate(self, relative_path: str) -> Path: ...
    def delete(self, relative_path: str) -> None: ...
    def free_bytes(self) -> int: ...


@dataclass(frozen=True)
class SavedLogo:
    logo_path: str  # relativas a STORAGE_ROOT (DATA-R003)
    icon_path: str


Fingerprint = Callable[[str], str]


class IdentityStore(Protocol):
    """Los repositorios del modulo dentro de una misma transaccion (IDN-R013)."""

    workshops: WorkshopRepository
    accounts: AccountRepository
    sessions: SessionRepository
    login_attempts: LoginAttemptsRepository
    installation: InstallationRepository
    audit: AuditLog


IdentityTransaction = Callable[[], AbstractContextManager[IdentityStore]]
```

| Método | Qué garantiza |
|---|---|
| `add` y `update` de talleres y cuentas | `ConflictError` si el nombre está ocupado. Lo decide el índice único, no una consulta previa |
| `update` de talleres y cuentas | `NotFoundError` si no existe. Una cuenta se busca en su taller: no sirve para tocar la de otro ni para cambiarla de taller |
| `AccountRepository.get`, `list_page` | Solo ven el taller indicado (`WKS-R003`) |
| `AccountRepository.find_by_username` | No pide taller: al entrar aún no se conoce. Solo para el acceso y los comandos del servidor |
| `AccountRepository.find_owner` | No pide taller: solo para que el `admin` restablezca una contraseña. No devuelve otros roles |
| `SessionRepository.find_active` | La sesión con su cuenta y su taller. `None` si ha caducado o si alguno está desactivado |
| `PasswordHasher.verify` | `False` solo si la contraseña es otra. Un hash dañado es un error, no un acceso fallido |
| `PasswordHasher.hash`, `verify` | Dos a la vez como mucho, entre las dos. Las demás esperan (`IDN-R016`) |
| `PasswordHasher.needs_rehash` | Si se calculó con un coste distinto del actual. En ese caso se actualiza al entrar |
| `InstallationRepository.get` | Siempre hay una: la migración la crea con «Open Garage» y sin logo |
| `LogoFiles.save` | Lee el tamaño antes de abrir el PNG, lo vuelve a guardar sin nada más que la imagen y saca el icono (`IDN-R019`). `InvalidLogoError` si no vale, sin dejar nada en el disco. Los nombres de los ficheros son nuevos cada vez y no dicen nada |
| `LogoFiles.delete` | No falla si el fichero ya no está |
| `IdentityTransaction` | Hay dos: una para escribir y otra solo para leer, que no espera a quien escribe. La sesión se comprueba en cada petición con la segunda |

La contraseña se comprueba siempre **fuera** de la transacción: Argon2id tarda décimas de
segundo y bloquearía las demás escrituras (`PERS-R002`). Después se vuelve a leer la cuenta.
Si entre tanto la han restablecido o desactivado, no se entra, y un cambio de contraseña a
medias no se guarda.

Al gestionar talleres y cuentas se comprueba, ya dentro de la transacción, que la cuenta y el
taller de quien lo pide siguen activos. Si no, `unauthenticated`. Sin esto, dos responsables
que se desactivan a la vez dejarían el taller sin ninguno, y nadie podría arreglarlo desde la
web.

Las sesiones caducadas y los intentos de hace más de 24 horas se limpian al entrar alguien,
sin tarea periódica.

## Comandos del servidor

```bash
docker compose exec api python -m app.cli create-admin
docker compose exec api python -m app.cli reset-admin-password
docker compose exec api python -m app.cli grant-admin
```

| Comando | Pide | Hace |
|---|---|---|
| `create-admin` | Nombre del taller, usuario y contraseña, dos veces | Crea el taller y su cuenta `admin` |
| `reset-admin-password` | Usuario de una cuenta `admin` y contraseña nueva, dos veces | Cambia la contraseña, cierra sus sesiones y anula la espera |
| `grant-admin` | Usuario de un responsable activo. Enseña su taller y pide escribir «sí» | Hace la cuenta `admin` en su mismo taller, con su contraseña, y cierra sus sesiones |

Puede haber varios administradores: cada `create-admin` crea otro taller con el suyo, y
`grant-admin` deja al nuevo en el taller que ya tenía. No hay comando para deshacerlo.

La contraseña se escribe sin que se vea y no se admite como argumento: quedaría en el
historial del terminal. Donde no se puede ocultar, por ejemplo con `docker compose exec -T`,
el comando se niega a pedirla. `grant-admin` no pide ninguna y funciona también sin terminal.
Si algo no es válido, no se guarda nada y termina con código 1.

## Esquema de datos

| Tabla | Columna | Tipo | Nulo | Notas |
|---|---|---|---|---|
| `workshop` | `id` | TEXT | No | Clave primaria, UUID |
| | `name` | TEXT | No | Único |
| | `is_active` | BOOLEAN | No | |
| | `created_at` | DATETIME | No | UTC |
| `account` | `id` | TEXT | No | Clave primaria, UUID |
| | `workshop_id` | TEXT | No | Clave ajena a `workshop`. Índice |
| | `username` | TEXT | No | Único, en minúsculas |
| | `password_hash` | TEXT | No | Argon2id |
| | `role` | TEXT | No | Solo `admin`, `owner` o `user` |
| | `is_active` | BOOLEAN | No | |
| | `temporary_password_expires_at` | DATETIME | Sí | Con valor, la contraseña es temporal |
| | `created_at` | DATETIME | No | UTC |
| `session` | `token_hash` | TEXT | No | Clave primaria. Huella, nunca el identificador |
| | `account_id` | TEXT | No | Clave ajena a `account`. Índice |
| | `created_at` | DATETIME | No | UTC |
| | `expires_at` | DATETIME | No | UTC |
| `login_attempt` | `username_hash` | TEXT | No | Clave primaria. Huella del nombre escrito |
| | `failures` | INTEGER | No | Fallos seguidos |
| | `last_attempt_at` | DATETIME | No | UTC |
| `audit_log` | `id` | TEXT | No | Clave primaria, UUID |
| | `occurred_at` | DATETIME | No | UTC. Índice |
| | `actor_account_id` | TEXT | Sí | Sin valor: comando del servidor |
| | `workshop_id` | TEXT | Sí | Taller afectado. Sin valor: acción común |
| | `action` | TEXT | No | Por ejemplo, `account.password_reset` |
| | `target_id` | TEXT | No | Lo que se ha modificado |
| `installation` | `id` | INTEGER | No | Clave primaria. Siempre 1: hay una sola fila |
| | `name` | TEXT | No | El nombre de la aplicación |
| | `logo_path` | TEXT | Sí | Ruta relativa a `STORAGE_ROOT` (`DATA-R003`). Sin valor, no hay logo |
| | `icon_path` | TEXT | Sí | Igual. Tiene valor si y solo si lo tiene `logo_path` |
| | `updated_at` | DATETIME | No | UTC |

- La huella es HMAC-SHA-256 con `SECRET_KEY`. Cambiar esa clave cierra todas las sesiones.
- El identificador de sesión son 32 bytes aleatorios.
- `session` y `login_attempt` no llevan `workshop_id`: son datos de acceso, no del taller.
- `installation` tampoco: es de toda la instalación. La migración crea su fila: «Open Garage», sin logo.
- Las anotaciones del nombre y el logo en `audit_log` no llevan taller, y su `target_id` es
  `installation`.

## Registro

| Evento | Cuándo | Datos |
|---|---|---|
| `login_failed` | Acceso fallido, o contraseña actual incorrecta al cambiarla | `account_id`, si la cuenta existe |
| `login_throttled` | Intento durante la espera | `account_id`, si la cuenta existe |

Nunca se anota el nombre escrito (`IDN-R011`).

## Eventos

Ninguno.
