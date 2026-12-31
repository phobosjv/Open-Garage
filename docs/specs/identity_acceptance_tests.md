# Criterios de aceptación — `identity`

> Fuente de verdad de los tests (`TEST-R002`). Se escriben antes del código y no se
> modifican para que pasen (`TEST-R001`). Talleres, nombres y contraseñas son inventados.

## Camino feliz

### AC-001 — Primer administrador
- **Dado** una instalación sin cuentas
- **Cuando** se ejecuta `create-admin` y se escriben taller, usuario y contraseña
- **Entonces** esa cuenta entra con rol `admin`, y la contraseña no ha aparecido en pantalla.

### AC-002 — Entrar
- **Dado** una cuenta activa
- **Cuando** se envían su usuario y su contraseña
- **Entonces** responde 201 con su rol y su taller, y la cookie lleva `HttpOnly`,
  `SameSite=Lax` y `Secure`.

### AC-003 — Salir
- **Dado** una sesión abierta
- **Cuando** se cierra y después se vuelve a enviar la misma cookie
- **Entonces** responde 401 `unauthenticated`.

### AC-004 — Alta de un taller
- **Dado** un `admin`
- **Cuando** crea un taller con su primer responsable
- **Entonces** recibe una contraseña temporal, que no aparece en ninguna respuesta posterior.

### AC-005 — Primera entrada
- **Dado** una cuenta con contraseña temporal
- **Cuando** entra y usa cualquier ruta que no sea cambiarla, consultar su sesión o salir
- **Entonces** responde 403 `password_change_required`.
- **Y** después de cambiarla, trabaja con normalidad.

### AC-006 — Alta de una cuenta
- **Dado** un `owner`
- **Cuando** crea una cuenta `user` y otra `owner`
- **Entonces** las dos pertenecen a su taller y aparecen en su lista, y en la de ningún otro.

### AC-007 — Cambiar la contraseña
- **Dado** una cuenta con la sesión abierta en dos navegadores
- **Cuando** cambia la contraseña en uno
- **Entonces** ese sigue dentro, el otro recibe 401 y la contraseña anterior deja de valer.

### AC-008 — Restablecer la contraseña de otra persona
- **Dado** un `owner` y una cuenta de su taller, o un `admin` y un `owner` de otro taller
- **Cuando** restablece su contraseña
- **Entonces** recibe una temporal, la anterior deja de valer y se cierran las sesiones de
  esa cuenta.
- **Y** `audit_log` guarda quién lo hizo, sobre qué cuenta y cuándo.

### AC-009 — Recuperar la contraseña del administrador
- **Dado** un `admin` que la ha olvidado, con una sesión abierta y en espera por accesos
  fallidos
- **Cuando** se ejecuta `reset-admin-password` y se escribe una nueva
- **Entonces** entra con ella sin esperar, la anterior deja de valer y la sesión que tenía
  abierta se ha cerrado.
- **Y** `audit_log` guarda sobre qué cuenta y cuándo, sin autor.

### AC-010 — Hacer administrador a un responsable
- **Dado** `paco`, responsable de «Taller Sur», con una sesión abierta
- **Cuando** se ejecuta `grant-admin`, se escribe su nombre y se confirma
- **Entonces** su sesión se ha cerrado, y entra con la misma contraseña, con rol `admin` y en
  «Taller Sur».
- **Y** `audit_log` guarda sobre qué cuenta y cuándo, sin autor.

### AC-011 — Cambiar el nombre de la aplicación
- **Dado** un `admin`
- **Cuando** le pone «Talleres Ruiz»
- **Entonces** `GET /api/v1/installation` lo devuelve, también sin sesión.
- **Y** `audit_log` guarda quién lo cambió y cuándo, sin taller.

### AC-012 — Poner y quitar el logo
- **Dado** un `admin` y un PNG transparente de 400 × 100 px
- **Cuando** lo pone como logo
- **Entonces** sin sesión se descargan el logo, de 400 × 100 px, y el icono, de 400 × 400 px, con el logo
  entero en el centro y transparente alrededor.
- **Y** al quitarlo, `logo_url` e `icon_url` valen `null`, las dos imágenes responden 404 y sus ficheros
  ya no están en el almacén.
- **Y** `audit_log` guarda las dos acciones.

## Casos límite

### AC-101 — Caducidad por falta de uso
- **Dado** una sesión que se usa cada 20 días
- **Cuando** pasan tres meses
- **Entonces** sigue abierta.
- **Y** tras 30 días sin usarla, responde 401.

### AC-102 — Mayúsculas y espacios en el nombre
- **Dado** la cuenta `paco`
- **Cuando** entra escribiendo «Paco » con mayúscula y un espacio al final
- **Entonces** entra.
- **Y** crear otra cuenta `PACO` responde 409.

### AC-103 — Espera creciente
- **Dado** cinco fallos seguidos con el mismo nombre
- **Cuando** se intenta otra vez, incluso con la contraseña correcta
- **Entonces** responde 429 con los segundos que faltan.
- **Y** pasada la espera, la contraseña correcta entra y la cuenta de fallos vuelve a cero.

### AC-104 — Espera con un nombre que no existe
- **Dado** cinco fallos seguidos con un nombre que no es de nadie
- **Cuando** se intenta otra vez
- **Entonces** la respuesta es la misma que con un nombre real.

### AC-105 — Contraseña temporal caducada
- **Dado** una contraseña temporal creada hace más de 7 días
- **Cuando** se usa para entrar
- **Entonces** responde 401 `invalid_credentials`.

### AC-106 — Desactivar y reactivar una cuenta
- **Dado** una cuenta con la sesión abierta
- **Cuando** se desactiva
- **Entonces** su siguiente petición responde 401 y no puede volver a entrar.
- **Y** al reactivarla, entra con la misma contraseña.

### AC-107 — Desactivar y reactivar un taller
- **Dado** un taller con varias sesiones abiertas
- **Cuando** el `admin` lo desactiva
- **Entonces** todas dejan de valer y nadie de ese taller puede entrar.
- **Y** al reactivarlo, sus cuentas y sus datos siguen como estaban.

### AC-108 — Dos altas a la vez con el mismo nombre
- **Dado** dos peticiones simultáneas para crear `lola`
- **Cuando** se atienden
- **Entonces** una responde 201, la otra 409, y existe una sola cuenta.

### AC-109 — Paginación
- **Dado** un taller con 60 cuentas
- **Cuando** se piden sin `limit`
- **Entonces** llegan 50 y el total.
- **Y** pedir `limit=101` responde 422.
- **Y** un `offset` de más de 1.000.000 responde 422, no un error del servidor.

### AC-110 — Intentos simultáneos
- **Dado** cuatro fallos seguidos con un nombre
- **Cuando** llegan diez intentos a la vez con ese nombre
- **Entonces** solo en uno se comprueba la contraseña; los demás reciben 429.

### AC-111 — Dos responsables se desactivan a la vez
- **Dado** los dos únicos `owner` de un taller
- **Cuando** cada uno desactiva al otro al mismo tiempo
- **Entonces** solo uno lo consigue, el otro recibe 401 y el taller conserva un
  responsable.

### AC-112 — Repetir un cambio ya hecho
- **Dado** una cuenta y un taller desactivados
- **Cuando** se vuelven a desactivar
- **Entonces** responde 200 y `audit_log` no guarda otra anotación.

### AC-113 — Muchos accesos a la vez
- **Dado** diez personas, con cuenta o sin ella
- **Cuando** entran a la vez con nombres distintos
- **Entonces** las contraseñas se comprueban de dos en dos y todas reciben su respuesta.
- **Y** la API no se queda sin memoria.

### AC-114 — Un logo sin datos ocultos
- **Dado** un PNG con texto, una fecha y un perfil de color en sus bloques
- **Cuando** se pone como logo
- **Entonces** lo que se descarga es la misma imagen, sin ninguno de esos bloques.

### AC-115 — Cambiar de logo
- **Dado** un logo puesto
- **Cuando** se pone otro
- **Entonces** cambian `logo_url` e `icon_url`, y los ficheros del anterior ya no están en el almacén.

### AC-116 — Espacios alrededor del nombre
- **Dado** el nombre « Talleres Ruiz »
- **Cuando** el `admin` lo guarda
- **Entonces** queda «Talleres Ruiz».

### AC-117 — Una instalación nueva
- **Dado** una base de datos recién creada
- **Cuando** se pide `GET /api/v1/installation`
- **Entonces** se llama «Open Garage» y no tiene logo.

## Casos de error

### AC-201 — Un acceso fallido no da pistas
- **Dado** un usuario inexistente, una contraseña incorrecta, una cuenta desactivada y un
  taller desactivado
- **Cuando** se intenta entrar en cada caso
- **Entonces** el código y el mensaje son idénticos, y en todos se comprueba una contraseña.

### AC-202 — Ninguna ruta abierta por descuido
- **Dado** la aplicación con `APP_ENV=production`
- **Cuando** se recorren todas las rutas registradas, sin sesión
- **Entonces** todas responden 401, salvo las seis de la lista pública.

### AC-203 — Rol insuficiente
- **Dado** una cuenta `user` y otra `owner`
- **Cuando** la primera usa las rutas de cuentas y la segunda las de talleres
- **Entonces** responde 403 `permission_denied`.

### AC-204 — Cuenta de otro taller
- **Dado** dos talleres con cuentas
- **Cuando** el `owner` de uno intenta ver, desactivar o restablecer una cuenta del otro
- **Entonces** responde 404, igual que con una cuenta inexistente, y no cambia nada.

### AC-205 — El taller no se puede elegir
- **Dado** un `owner`
- **Cuando** crea una cuenta añadiendo el `workshop_id` de otro taller
- **Entonces** responde 422 y no se crea nada.

### AC-206 — Nombre ocupado en otro taller
- **Dado** la cuenta `paco` en un taller
- **Cuando** el `owner` de otro intenta crear `paco`
- **Entonces** responde 409, sin decir en qué taller está ni si sigue activa.

### AC-207 — Contraseña no válida
- **Dado** una cuenta que va a cambiar su contraseña
- **Cuando** escribe una de 11 caracteres, su nombre de usuario o la misma que tenía
- **Entonces** responde 422, nombra el campo y no repite lo escrito.

### AC-208 — Cuentas protegidas
- **Dado** un `owner` del mismo taller que el `admin`
- **Cuando** intenta desactivar o restablecer la cuenta `admin`, o la suya propia
- **Entonces** responde 403.
- **Y** crear una cuenta con rol `admin` responde 422.
- **Y** si el `admin` intenta desactivar su propio taller, responde 409.

### AC-209 — El administrador no se cuela en otro taller
- **Dado** un `admin` y otro taller en marcha
- **Cuando** intenta desactivar uno de sus responsables, o ver, desactivar o restablecer una
  cuenta `user`
- **Entonces** responde 404.
- **Y** toda cuenta que crea fuera del alta de un taller queda en el suyo.

### AC-210 — Nada sensible guardado ni registrado
- **Dado** un acceso correcto, uno fallido, una contraseña temporal y un cambio de contraseña
- **Cuando** se revisan los registros y la base de datos
- **Entonces** no aparecen contraseñas ni el identificador de sesión.
- **Y** tampoco el nombre escrito en el acceso fallido.

### AC-211 — La acción y su anotación van juntas
- **Dado** un fallo al escribir en `audit_log`
- **Cuando** se desactiva una cuenta
- **Entonces** responde 500 y la cuenta sigue activa.

### AC-212 — Comando con datos no válidos
- **Dado** `create-admin` con dos contraseñas distintas o con un nombre ocupado
- **Cuando** termina
- **Entonces** explica el motivo, sale con código 1 y no ha creado ni la cuenta ni el taller.

### AC-213 — Recuperar una cuenta que no es de administrador
- **Dado** `reset-admin-password` con el nombre de un `owner`, o con uno que no existe
- **Cuando** termina
- **Entonces** explica el motivo, sale con código 1 y no ha cambiado ninguna contraseña.

### AC-214 — La contraseña no se puede ocultar
- **Dado** cualquiera de los dos comandos, sin un terminal
- **Cuando** toca escribir la contraseña
- **Entonces** no la pide, explica el motivo, sale con código 1 y no guarda nada.

### AC-215 — Cambio de un taller sin decir cuál
- **Dado** un `admin`
- **Cuando** envía un cambio sin ningún campo, o con uno a `null`
- **Entonces** responde 422 y el taller sigue igual.

### AC-216 — Alta de un taller con un nombre ocupado
- **Dado** el taller «Taller Sur» y la cuenta `paco`
- **Cuando** el `admin` crea otro taller con uno de esos dos nombres
- **Entonces** responde 409, dice cuál es y no crea ni el taller ni la cuenta.

### AC-217 — Hacer administrador a quien no se puede
- **Dado** `grant-admin` con el nombre de un `user`, de un `admin`, de una cuenta desactivada,
  de una de un taller desactivado o de una que no existe, o sin confirmarlo
- **Cuando** termina
- **Entonces** explica el motivo, sale con código 1 y no ha cambiado nada.

### AC-218 — Solo el administrador cambia el nombre y el logo
- **Dado** un `owner`, un `user` y alguien sin sesión
- **Cuando** intentan cambiar el nombre, poner el logo o quitarlo
- **Entonces** los dos primeros reciben 403 y el tercero 401, y nada ha cambiado.
- **Y** la imagen enviada no se ha llegado a abrir.

### AC-219 — Un logo que no vale
- **Dado** un JPG, un PNG de 513 px de lado, un PNG animado y un fichero dañado
- **Cuando** el `admin` intenta poner cada uno
- **Entonces** responde 422 y sigue el logo que había, sin ficheros nuevos en el almacén.
- **Y** con más de 1 MB responde 413.

### AC-220 — Un PNG preparado para gastar memoria
- **Dado** un PNG de pocos KB que dice medir 30.000 × 30.000 px
- **Cuando** el `admin` intenta ponerlo como logo
- **Entonces** responde 422 sin haberlo abierto entero: la memoria apenas sube.

### AC-221 — Un nombre que no vale
- **Dado** un nombre vacío, uno de 41 caracteres y otro con un salto de línea
- **Cuando** el `admin` intenta guardar cada uno
- **Entonces** responde 422 en `body.name`, y sigue el nombre que había.

## Degradación

### AC-301 — Sin IA y sin internet
- **Dado** `LLM_ENABLED=false` y sin salida a internet
- **Cuando** se usa el módulo
- **Entonces** todo funciona con normalidad.

## Comprobación manual en el servidor

### AC-401 — Tiempo de acceso
- **Dado** la aplicación en el servidor
- **Cuando** se entra con una contraseña correcta
- **Entonces** responde en menos de 2 segundos. Si no, hay que revisar los valores de
  Argon2id.

## Cómo se comprueba cada uno

| Criterios | Dónde |
|---|---|
| Reglas de contraseñas, nombres, esperas y permisos | `backend/tests/unit/`, sin base de datos (`TEST-R003`) |
| AC-001 a AC-301 | `backend/tests/integration/`, con SQLite real y un reloj simulado |
| AC-113 | El turno, en `backend/tests/unit/`. La memoria, a mano, con un tope de 320 MB. Hecha el 2026-12-25: 40 accesos a la vez, 213 MB |
| AC-401 | A mano, en el servidor. Hecha el 2026-12-22: 0,2 segundos |

## Trazabilidad

| Regla | Criterios |
|---|---|
| `IDN-R001` | AC-006, AC-205 |
| `IDN-R002` | AC-102, AC-108, AC-206, AC-216 |
| `IDN-R003` | AC-004, AC-006, AC-209, AC-216 |
| `IDN-R004` | AC-001, AC-009, AC-208, AC-212, AC-213 |
| `IDN-R005` | AC-004, AC-005, AC-105 |
| `IDN-R006` | AC-008, AC-208 |
| `IDN-R007` | AC-007, AC-008, AC-009, AC-106, AC-107, AC-111 |
| `IDN-R008` | AC-106, AC-107 |
| `IDN-R009` | AC-104, AC-201 |
| `IDN-R010` | AC-103, AC-104, AC-110 |
| `IDN-R011` | AC-210 |
| `IDN-R012` | AC-202 |
| `IDN-R013` | AC-008, AC-211 |
| `IDN-R014` | AC-101 |
| `IDN-R015` | AC-207 |
| `IDN-R016` | AC-113 |
| `IDN-R017` | AC-011, AC-012, AC-116, AC-117, AC-218, AC-221 |
| `IDN-R018` | AC-011, AC-012, AC-202 |
| `IDN-R019` | AC-012, AC-114, AC-115, AC-219, AC-220 |
| `SEC-R001` | AC-210, AC-214 |
| `SEC-R002` | AC-002, AC-003 |
| `SEC-R003` | AC-004, AC-006 |
| `SEC-R004` | AC-103, AC-110 |
| `SEC-R005` | AC-202, AC-203, AC-218 |
| `WKS-R002` | AC-205 |
| `WKS-R003`, `WKS-R004`, `TEST-R010` | AC-204 |
| `WKS-R005` | AC-209 |
| `API-R001` | AC-205, AC-215 |
| `API-R004` | AC-109 |
| `ARCH-R008` | AC-301 |
| `ARCH-R009` | AC-401 |
| `DATA-R009` | AC-008, AC-009, AC-112, AC-211 |
