# Spec — `jobs`

- **Contexto:** `jobs`
- **Épica:** `E6`
- **Estado:** aprobada
- **ADRs relacionados:** 0001, 0004, 0005, 0018

## Propósito

Hacer en segundo plano lo que tarda, sin que nadie tenga que esperar delante de la pantalla y sin
que se pierda si el equipo se apaga.

## Alcance

- Una cola de trabajos guardada en la base de datos.
- Poner en ella cada documento que se sube, y los que ya había.
- El worker que los hace de uno en uno, reintenta los que fallan y se recupera de un apagón.
- Un resumen de la cola para el `admin`, y volver a intentar lo que ha fallado.

## Fuera de alcance

- Lo que se hace con cada documento: sacar su texto, el OCR y la versión en PDF de Word y Excel.
  Es de E7. Hasta entonces, los documentos esperan en la cola.
- Mostrar en cada documento si ya está preparado (E7).
- Pantallas: la página de estado es de E11, en [`system_spec.md`](system_spec.md).
- Trabajos a una hora fija, como una copia de seguridad diaria (E11).
- Cancelar un trabajo, o cambiarlo de orden a mano.
- Repartir los trabajos entre varios equipos (ADR-0004).

## Entidades y ciclo de vida

| Entidad | Descripción | De quién es | Estados |
|---|---|---|---|
| `Job` | Algo que hay que hacer con un documento | De la instalación | Pendiente, en curso, hecho o fallido |

```
             lo toma el worker            sale bien
Pendiente ───────────────────► En curso ───────────► Hecho
    ▲  ▲                         │    │
    │  └─ falla y quedan intentos┘    │ falla y no quedan intentos,
    │                                 │ o el fallo no tiene arreglo
    └───────── reintentar ─────── Fallido
```

Uno hecho también vuelve a estar pendiente si se pide otra vez (`JOB-R003`).

Hay dos tipos de trabajo: **preparar un documento** y **leer con OCR** sus páginas escaneadas. En qué
consisten está en [`ingestion`](ingestion_spec.md). El segundo trabaja por tandas: al terminar cada
una vuelve a estar pendiente, y no cuenta como intento.

## Quién puede hacer qué

| Acción | `user` | `owner` | `admin` |
|---|---|---|---|
| Poner un documento en la cola, al subirlo | Sí | Sí | Sí |
| Ver el resumen de la cola | No | No | Sí |
| Reintentar todos los trabajos fallidos | No | No | Sí |

## Reglas de negocio

| ID | Regla |
|---|---|
| `JOB-R001` | Todo documento que se sube entra en la cola en la misma operación: o se guardan los dos, o ninguno. |
| `JOB-R002` | Se hace un solo trabajo cada vez. |
| `JOB-R003` | Un documento tiene como mucho un trabajo de cada tipo. Pedirlo otra vez devuelve a la cola el que ya tenía. |
| `JOB-R004` | Un trabajo se intenta hasta cuatro veces, con esperas de 1, 5 y 25 minutos. Si el fallo no tiene arreglo, no se repite. |
| `JOB-R005` | Un trabajo interrumpido vuelve a la cola. Si el worker se paró de forma ordenada, ese intento no cuenta. |
| `JOB-R006` | De un fallo se guarda un motivo de una lista cerrada, nunca el texto del error. |
| `JOB-R007` | El `admin` ve cuántos trabajos hay en cada estado y por qué fallan. No ve de qué documentos ni de qué taller son. |
| `JOB-R008` | Al eliminar un documento desaparecen sus trabajos. |

Aclaraciones:

- **`JOB-R001`.** El documento se puede consultar y descargar desde el primer momento, esté su
  trabajo como esté (`DOC-R004`).
- **`JOB-R002`.** Dos a la vez no acabarían antes: solo harían que el servidor respondiera peor a
  todo lo demás (ADR-0004).
- **`JOB-R003`.** Si está en curso, se deja como está.
- **`JOB-R004`.** Un fallo pasajero, como quedarse sin espacio, se arregla a menudo solo. Un PDF
  dañado seguirá dañado: repetirlo cuatro veces solo ocuparía el servidor. Quien hace el trabajo
  sabe en qué caso está. Ante un error que nadie había previsto, se reintenta.
- **`JOB-R005`.** Un apagón sí cuenta como intento. Si no, un documento que agotase la memoria
  tumbaría el worker una y otra vez, para siempre.
- **`JOB-R006`.** El texto de un error puede llevar el título del documento o parte de su contenido
  (`DATA-R002`).
- **`JOB-R007`.** El `admin` puede saber que algo va mal y volver a intentarlo cuando lo arregle,
  sin ver documentos privados de otros talleres (`WKS-R005`).

## Orden

1. Primero, lo que se acaba de subir. Después, lo que se rehace en bloque y lo que ya estaba. Al
   final, el OCR, que es lo más lento.
2. Dentro de cada grupo, lo que lleva más tiempo esperando.

Un trabajo que espera para reintentarse no frena a los demás.

## Invariantes

- Todo trabajo es de un documento que existe.
- Nunca hay dos trabajos en curso.
- Mientras se hace un trabajo no hay ninguna transacción abierta (`PERS-R002`).
- Ningún trabajo se queda en curso si nadie lo está haciendo.

## Casos particulares

- **Documento en la papelera.** Se prepara igual: se puede recuperar.
- **Documento eliminado mientras se prepara.** El trabajo acaba y su resultado se descarta.
- **El mismo fichero en dos talleres.** Son dos documentos y se preparan los dos. Si el segundo
  estuviera listo al instante, su taller sabría que otro ya lo tenía (`WKS-R004`).
- **Un tipo de trabajo que el worker no conoce.** Se queda pendiente, sin gastar intentos. Así, lo
  que se suba antes de instalar E7 se preparará después.
- **Los documentos que ya había.** Entran en la cola al actualizar la base de datos.

## Validaciones

Ninguna: las dos rutas no reciben datos.

## Errores esperados

| Código | Cuándo | Qué ve el usuario |
|---|---|---|
| `permission_denied` | Quien pregunta no es `admin` | «No tienes permiso para esta operación» |

Motivos por los que falla un trabajo. Los propios de cada tipo están en
[`ingestion`](ingestion_spec.md):

| Motivo | Cuándo |
|---|---|
| `unexpected_error` | Un error que no estaba previsto. El detalle queda en el registro del servidor |
| `interrupted` | El worker se apagó a mitad, también en el último intento |

## Retención

- No se borra nada de forma automática (`DATA-R005`), y la cola no crece sin límite: hay como mucho
  un trabajo de cada tipo por documento (`JOB-R003`).
- Un trabajo desaparece con su documento, que solo se elimina a mano (`DOC-R012`).

## Dependencias

- Depende de E1 (el worker), E2 (la sesión, los roles y `AuditLog`) y E5 (los documentos).
- `documents` emite `DocumentIngested` y no sabe quién lo atiende. `container.py` lo une con la
  cola (`ARCH-R002`).
- El evento se atiende **dentro de la misma transacción** (`ARCH-R010`, nueva). Si se atendiera
  después, un corte de luz entre las dos cosas dejaría un documento sin preparar, y nadie lo sabría.
- Cuenta con que haya un solo worker. Lo asegura `docker-compose.yml`, que da a su contenedor un
  nombre fijo.

## Pendiente para otros módulos

- **E7.** Qué se hace con cada documento, con un tope de tiempo, porque la cola no puede cortar un
  trabajo desde fuera. Mostrar en cada documento si está preparado, y dejar que su taller lo
  reintente. Está en [`ingestion`](ingestion_spec.md).
- **E11.** La página de estado, y avisar si el worker no está en marcha. Está en
  [`system_spec.md`](system_spec.md) (ADR-0028).

## Preguntas abiertas

- Ninguna.
