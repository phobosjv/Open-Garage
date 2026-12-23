# Criterios de aceptación — `jobs`

> Fuente de verdad de los tests (`TEST-R002`). Se escriben antes del código y no se
> modifican para que pasen (`TEST-R001`).

Salvo que se diga otra cosa, el worker tiene un procesador de prueba que hace lo que indica cada
criterio, y el reloj es simulado: ninguna prueba espera de verdad.

## Camino feliz

### AC-001 — Subir un documento lo pone en la cola
- **Dado** una cuenta de cualquier rol
- **Cuando** sube un documento
- **Entonces** responde 201 y hay un trabajo pendiente para ese documento.
- **Y** el documento ya se puede consultar y descargar.

### AC-002 — Hacer un trabajo
- **Dado** un documento con su trabajo pendiente
- **Cuando** el worker lo toma y el procesador termina bien
- **Entonces** el trabajo queda hecho, con un intento y sin motivo de fallo.
- **Y** mientras se hacía no había ninguna transacción abierta: otra cuenta ha podido subir un
  documento.

### AC-003 — Varios seguidos
- **Dado** tres documentos subidos uno tras otro
- **Cuando** el worker trabaja
- **Entonces** los hace en el orden en que se subieron, de uno en uno y sin esperar entre ellos.

### AC-004 — Resumen de la cola
- **Dado** trabajos en los cuatro estados, con fallidos por dos motivos
- **Cuando** el `admin` pide el resumen
- **Entonces** recibe cuántos hay en cada estado y cuántos fallidos por cada motivo, primero el más
  repetido.

### AC-005 — Reintentar los fallidos
- **Dado** dos trabajos fallidos, uno hecho y otro pendiente
- **Cuando** el `admin` pide reintentar
- **Entonces** los dos fallidos quedan pendientes, con cuatro intentos por delante, y el worker los
  toma sin espera.
- **Y** los otros dos no cambian.

### AC-006 — Documentos que ya había
- **Dado** una base de datos anterior a la cola, con documentos privados, compartidos y en la
  papelera
- **Cuando** se actualiza
- **Entonces** cada uno tiene un trabajo pendiente, y lo demás sigue igual.
- **Y** al volver a la versión anterior desaparece la cola, y los documentos siguen.

## Casos límite

### AC-101 — Lo recién subido va antes
- **Dado** varios trabajos pendientes de documentos que ya había
- **Cuando** alguien sube un documento
- **Entonces** el siguiente que se hace es el suyo.

### AC-102 — Una espera no frena a los demás
- **Dado** un trabajo que ha fallado y espera para reintentarse, y otro pendiente
- **Cuando** el worker busca trabajo
- **Entonces** hace el otro.

### AC-103 — Pedir otra vez un trabajo
- **Dado** un documento con su trabajo hecho, y otro con el suyo fallido
- **Cuando** se piden otra vez
- **Entonces** los dos quedan pendientes, con cuatro intentos por delante y sin duplicarse.
- **Y** si estaba en curso, no cambia.

### AC-104 — Documento en la papelera
- **Dado** un documento con su trabajo pendiente
- **Cuando** se envía a la papelera
- **Entonces** el trabajo se hace igual.

### AC-105 — Documento eliminado
- **Dado** un documento en la papelera con su trabajo pendiente, y otro que se está preparando
- **Cuando** el `owner` elimina los dos
- **Entonces** responde 204 en ambos casos y sus trabajos desaparecen.
- **Y** el worker termina el que tenía entre manos sin error y sigue con el siguiente.

### AC-106 — El mismo fichero en dos talleres
- **Dado** un documento privado ya preparado
- **Cuando** otro taller sube el mismo fichero
- **Entonces** el suyo queda pendiente, como cualquier otro.

### AC-107 — Un tipo de trabajo sin procesador
- **Dado** un worker sin ningún procesador instalado
- **Cuando** hay trabajos pendientes
- **Entonces** siguen pendientes, con cero intentos, y el worker no da error.

### AC-108 — Nada que hacer
- **Dado** una cola vacía
- **Cuando** el worker busca trabajo
- **Entonces** espera 5 segundos y vuelve a mirar.
- **Y** el resumen es todo ceros, con `failures` vacía.

### AC-109 — Parar a mitad de un trabajo
- **Dado** un trabajo en curso en su cuarto intento
- **Cuando** Docker pide al worker que pare
- **Entonces** el procesador recibe el aviso, el worker termina sin error y el trabajo queda
  pendiente con tres intentos contados.
- **Y** al arrancar otra vez, se hace.

### AC-110 — Nunca dos a la vez
- **Dado** un trabajo en curso y otro pendiente
- **Cuando** se intenta tomar otro
- **Entonces** no se toma ninguno.
- **Y** la base de datos rechaza que haya dos en curso, aunque el código fallara.

## Casos de error

### AC-201 — Fallo pasajero
- **Dado** un trabajo cuyo procesador falla y dice que se puede reintentar
- **Cuando** falla la primera, la segunda y la tercera vez
- **Entonces** vuelve a la cola, y no se toma hasta pasados 1, 5 y 25 minutos.
- **Y** si la siguiente sale bien, queda hecho y sin motivo de fallo.

### AC-202 — Cuarto fallo
- **Dado** un trabajo que ha fallado tres veces
- **Cuando** falla otra
- **Entonces** queda fallido con el motivo de la última, y no se vuelve a tomar.

### AC-203 — Fallo sin arreglo
- **Dado** un trabajo cuyo procesador falla y dice que no sirve de nada repetirlo
- **Cuando** falla por primera vez
- **Entonces** queda fallido, con un solo intento.

### AC-204 — Apagón a mitad de un trabajo
- **Dado** un trabajo en curso en su primer intento
- **Cuando** el worker se corta sin avisar y vuelve a arrancar
- **Entonces** el trabajo vuelve a la cola con ese intento contado y el motivo `interrupted`.
- **Y** si era el cuarto, queda fallido.

### AC-205 — Error inesperado
- **Dado** un procesador que lanza un error no previsto, con un título inventado en su texto
- **Cuando** el worker hace el trabajo
- **Entonces** el motivo es `unexpected_error`, sin el texto del error, y se reintenta.
- **Y** el worker sigue con el siguiente trabajo.

### AC-206 — Base de datos ocupada
- **Dado** una base de datos que no responde a tiempo
- **Cuando** el worker busca trabajo, o anota un resultado
- **Entonces** lo registra y sigue en marcha.
- **Y** cuando la base de datos responde, ningún trabajo se ha quedado en curso para siempre.

### AC-207 — No se puede poner en la cola
- **Dado** un fallo al anotar el trabajo
- **Cuando** alguien sube un documento
- **Entonces** responde 500, y no quedan ni el documento ni su fichero.

### AC-208 — Subida rechazada
- **Dado** un fichero repetido, y otro con un formato que no se admite
- **Cuando** se intentan subir
- **Entonces** responde 409 y 422, y la cola no cambia.

### AC-209 — Permisos
- **Dado** un `user`, un `owner` y alguien sin sesión
- **Cuando** piden el resumen, o reintentar
- **Entonces** reciben 403 los dos primeros y 401 el último, y la cola no cambia.

### AC-210 — El resumen no revela nada
- **Dado** dos talleres con trabajos pendientes y fallidos
- **Cuando** el `admin` pide el resumen y después reintenta
- **Entonces** ninguna respuesta lleva un identificador, un título, un fichero ni un taller.

### AC-211 — Registro de acciones
- **Dado** un trabajo fallido
- **Cuando** el `admin` reintenta dos veces seguidas
- **Entonces** se anota `jobs.retried` una sola vez, sin taller.

### AC-212 — Registro del servidor
- **Dado** un documento con un título y un nombre de fichero inventados
- **Cuando** su trabajo se hace, falla y se interrumpe
- **Entonces** el registro del worker lleva el tipo, el intento y el motivo, y nunca el título ni el
  nombre del fichero.

## Sin internet y sin IA

### AC-301 — Sin conexión
- **Dado** `LLM_ENABLED=false` y ninguna salida a internet
- **Cuando** se usa la cola
- **Entonces** todo funciona con normalidad.

## Cómo se comprueba cada uno

| Criterios | Dónde |
|---|---|
| Intentos, esperas y cambios de estado | `backend/tests/unit/`, sin base de datos (`TEST-R003`) |
| AC-001 a AC-301 | `backend/tests/integration/`, con SQLite real |
| AC-109 y AC-204 | Además, con el worker en marcha dentro de Docker |

## Trazabilidad

| Regla | Criterios |
|---|---|
| `JOB-R001` | AC-001, AC-006, AC-207, AC-208 |
| `JOB-R002` | AC-003, AC-110 |
| `JOB-R003` | AC-103 |
| `JOB-R004` | AC-005, AC-102, AC-201, AC-202, AC-203 |
| `JOB-R005` | AC-109, AC-204, AC-206 |
| `JOB-R006` | AC-205, AC-212 |
| `JOB-R007` | AC-004, AC-209, AC-210 |
| `JOB-R008` | AC-105 |
| `ARCH-R004` | AC-002, AC-107, AC-108 |
| `ARCH-R008` | AC-301 |
| `ARCH-R010` | AC-207 |
| `DATA-R002` | AC-205, AC-210, AC-212 |
| `DATA-R009` | AC-211 |
| `DOC-R004` | AC-001 |
| `DOC-R012` | AC-104, AC-105 |
| `PERS-R002` | AC-002 |
| `PERS-R004` | AC-006 |
| `WKS-R004` | AC-106 |
| `WKS-R005` | AC-210 |

AC-101 comprueba el apartado «Orden» de la especificación.
