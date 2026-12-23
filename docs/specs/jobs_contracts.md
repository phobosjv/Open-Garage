# Contratos — `jobs`

> **Fuente de verdad** (`API-R001`). Añadir es posible; cambiar o quitar, no.

Lo común a toda la API (sesión, cuerpos y errores) está en
[`identity_contracts.md`](identity_contracts.md). Qué significa cada estado, en
[`jobs_spec.md`](jobs_spec.md).

## Endpoints HTTP

| Ruta | Quién |
|---|---|
| `GET /api/v1/jobs/summary` | `admin` |
| `POST /api/v1/jobs/retries` | `admin` |

No hay lista de trabajos ni forma de consultar uno: diría de qué documento es (`JOB-R007`).

### `GET /api/v1/jobs/summary`

**200**:

```json
{
  "pending": 3,
  "running": 1,
  "done": 128,
  "failed": 2,
  "failures": [{ "reason": "unexpected_error", "count": 2 }]
}
```

| Campo | Contenido |
|---|---|
| `pending` | Los que esperan, también los que esperan para reintentarse |
| `running` | 0 o 1 |
| `failures` | Los fallidos, agrupados por motivo, primero el más repetido. Suman `failed`. Vacía si no hay |

Pueden aparecer motivos nuevos: la pantalla debe tener un texto para el que no conozca.

### `POST /api/v1/jobs/retries`

Devuelve a la cola todos los fallidos, con sus cuatro intentos otra vez. No recibe nada.

**200**: el resumen, ya actualizado. Si no había ninguno fallido, no cambia nada.

## Interfaces

```python
class JobKind(StrEnum):
    PREPARE_DOCUMENT = "document.prepare"
    READ_SCANNED_PAGES = "document.ocr"  # E7


class JobRepository(Protocol):
    """La cola. Es de la instalacion: no sabe de talleres."""

    def enqueue(
        self, kind: JobKind, document_id: str, priority: JobPriority, now: datetime
    ) -> None: ...
    def take_next(self, kinds: Collection[JobKind], now: datetime) -> Job | None: ...
    def find_running(self) -> Job | None: ...
    def save(self, job: Job) -> None: ...
    def retry_failed(self, now: datetime) -> int: ...
    def retry_failed_of(self, document_id: str, now: datetime) -> None: ...  # E7
    def list_of(self, document_ids: Collection[str]) -> Sequence[Job]: ...  # E7
    def summary(self) -> QueueSummary: ...


class JobsStore(Protocol):
    """Todo dentro de una misma transaccion (DATA-R009)."""

    jobs: JobRepository
    audit: AuditLog


JobsTransaction = Callable[[], AbstractContextManager[JobsStore]]

StopRequested = Callable[[], bool]


class JobHandler(Protocol):
    """Hace un tipo de trabajo. Se ejecuta en el worker, sin ninguna transaccion abierta."""

    def run(self, document_id: str, stop_requested: StopRequested) -> None: ...
```

| Método | Qué garantiza |
|---|---|
| `enqueue` | Si el documento ya tiene un trabajo de ese tipo, lo devuelve a la cola con sus cuatro intentos. Si está en curso, no hace nada |
| `take_next` | Lo toma y lo marca en curso en una sola instrucción, y cuenta el intento. Solo de los tipos indicados y si ya le toca. `None` si no hay ninguno o si hay otro en curso |
| `find_running` | El que está en curso. Entre un trabajo y otro no debería haber ninguno: si lo hay, se interrumpió |
| `save` | No falla si el trabajo ya no existe: su documento se eliminó mientras tanto |
| `retry_failed` | Cuántos ha devuelto a la cola |
| `retry_failed_of` | Lo mismo, solo con los de un documento |
| `list_of` | Los trabajos de esos documentos, para saber cómo va cada uno |
| `JobHandler.run` | Si termina sin error, el trabajo está hecho. Puede repetirse: hacerlo dos veces deja lo mismo que hacerlo una |

Lo que puede lanzar `run`:

| Error | Qué pasa |
|---|---|
| `JobFailedError(reason, can_retry)` | Se reintenta si `can_retry` y quedan intentos. Si no, queda fallido |
| `JobStoppedError` | Ha visto que se pide parar. Vuelve a la cola y el intento no cuenta |
| `JobPausedError` (E7) | Ha terminado una tanda y le queda más. Vuelve a la cola, conserva su turno y el intento no cuenta |
| Cualquier otro | `unexpected_error`, y se reintenta si quedan intentos. El detalle va al registro |

Quien hace un trabajo largo consulta `stop_requested` a menudo: el worker tiene que parar en menos de
10 segundos (AC-103 de [`cimientos`](cimientos_acceptance_tests.md)).

## El worker

Repite estos pasos:

1. Si hay un trabajo en curso, se interrumpió: lo devuelve a la cola, o lo da por fallido si ya no
   le quedan intentos. Espera lo mismo que tras un fallo: si es ese documento el que tumba el
   worker, los demás pasan antes.
2. Toma el siguiente, en una transacción corta.
3. Lo hace, sin transacción.
4. Anota el resultado, en otra transacción corta.
5. Si no había nada que hacer, espera 5 segundos. Si lo había, sigue sin esperar.

Un error en cualquiera de los pasos, como la base de datos ocupada, se registra, y el worker sigue
tras la espera.

Sin ningún `JobHandler` instalado, que es como queda E6, no toma nada.

## Esquema de datos

| Tabla | Columna | Tipo | Nulo | Notas |
|---|---|---|---|---|
| `job` | `id` | TEXT | No | Clave primaria, UUID |
| | `document_id` | TEXT | No | Clave ajena a `document`, con borrado en cascada. Único junto con `kind` |
| | `kind` | TEXT | No | `document.prepare` o, desde E7, `document.ocr` |
| | `state` | TEXT | No | `pending`, `running`, `done` o `failed`. Un índice único impide que haya dos `running` |
| | `priority` | INTEGER | No | 0, lo que se acaba de subir. 1, lo demás. 2, el OCR (E7) |
| | `attempts` | INTEGER | No | De 0 a 4 |
| | `reason` | TEXT | Sí | El motivo del último fallo. Obligatorio si está fallido |
| | `due_at` | DATETIME | No | UTC. No se toma antes. También ordena la cola |
| | `created_at` | DATETIME | No | UTC |
| | `started_at`, `finished_at` | DATETIME | Sí | UTC. Del último intento |

- Índice por `state`, `priority` y `due_at`.
- El `payload` de ADR-0004 es, por ahora, `document_id`. Si un trabajo futuro necesita otros datos,
  se añadirán entonces.
- No lleva taller (`WKS-R001`): no contiene nada privado y ninguna ruta lo devuelve. El taller es el
  de su documento.
- La migración crea un trabajo pendiente, con prioridad 1, por cada documento que ya exista.

## Registro de acciones

| Acción | Cuándo |
|---|---|
| `jobs.retried` | El `admin` devuelve a la cola los fallidos |

Se anota sin taller. Si no había ninguno fallido, no se anota.

## Registro del servidor

| Evento | Datos |
|---|---|
| `job_started` | `job_id`, `kind`, `attempt` |
| `job_done` | Los mismos y `duration_ms` |
| `job_failed` | Los de `job_done`, `reason` y `will_retry`. Si no estaba previsto, también `error` y `where` |
| `job_stopped` | Los de `job_done`. El worker se ha parado de forma ordenada |
| `job_paused` | Los de `job_done`. Ha terminado una tanda y le queda más (E7) |
| `job_interrupted` | `job_id`, `kind`, `attempt`, `reason` y `will_retry`. El worker se cortó a la mitad |
| `worker_error` | El detalle de un error de la propia cola, como la base de datos ocupada |

Nunca el título, el nombre del fichero ni su contenido (`DATA-R002`). Por eso, de un error
imprevisto al hacer un trabajo se anotan su tipo (`error`) y las líneas de código por las que pasó
(`where`), pero no su texto.

## Eventos

Atiende `DocumentIngested` y, desde E7, `ScannedPagesFound`. Los emite
[`documents`](documents_contracts.md). No emite ninguno.
