# Spec — `identity`

- **Contexto:** `identity`
- **Épica:** `E2`. El nombre y el logo de la aplicación, `E11` (parte 3)
- **Estado:** aprobada e implementada. El nombre y el logo, en el servidor y en la web; falta cambiarlos desde la web
- **ADRs relacionados:** 0009, 0012, 0015, 0016, 0026

## Propósito

Que cada persona entre con su cuenta y trabaje solo con los datos de su taller. De aquí
sale, en cada petición, quién la hace y desde qué taller. Todos los módulos siguientes
dependen de ese dato.

## Alcance

- Entrar, salir y cambiar la propia contraseña.
- Talleres: crear, renombrar, desactivar y reactivar.
- Cuentas: crear, desactivar, reactivar y restablecer la contraseña.
- Comandos en el servidor para crear un administrador, recuperar su contraseña y hacer
  administrador a un responsable.
- Espera creciente tras varios accesos fallidos.
- Registro de las acciones de administración en `audit_log`, común a todos los módulos.
- Sesión obligatoria en toda la API, también en las rutas de módulos futuros.
- El nombre de la aplicación y su logo, que se ven antes de entrar (E11, ADR-0026).

## Fuera de alcance

- Pantallas: empiezan en E8. Hasta entonces se prueba desde `/api/docs`, en desarrollo.
- Consultar `audit_log` desde la web (E11).
- Borrar talleres o cuentas, y cambiar una cuenta de taller.
- Cambiar el rol de una cuenta, salvo hacer administrador a un responsable desde el servidor.
  Tampoco se le quita después.
- Segundo factor (ADR-0009) y recuperación por correo.

## Entidades y ciclo de vida

| Entidad | Descripción | Estados |
|---|---|---|
| `Workshop` | Taller | activo, desactivado |
| `Account` | Cuenta de una persona en un taller | activa, desactivada. Su contraseña es temporal o definitiva |
| `Session` | Un navegador con la sesión abierta | vigente, caducada |
| `LoginAttempts` | Accesos fallidos seguidos con un mismo nombre | libre, en espera |
| `AuditEntry` | Quién hizo qué y cuándo | no cambia nunca |
| `Installation` | La instalación: el nombre de la aplicación y su logo | una sola, con logo o sin él |

## Quién puede hacer qué

| Acción | `user` | `owner` | `admin` |
|---|---|---|---|
| Entrar, salir y cambiar su contraseña | Sí | Sí | Sí |
| Ver y gestionar las cuentas `user` y `owner` de su taller | No | Sí | Sí |
| Crear, renombrar, desactivar y reactivar talleres | No | No | Sí |
| Ver los responsables de otros talleres y restablecer su contraseña | No | No | Sí |
| Cambiar el nombre de la aplicación, y poner o quitar su logo | No | No | Sí |

Ver el nombre y el logo no exige sesión (`IDN-R018`).

En su propio taller, el `admin` hace también de responsable. Nadie puede desactivar su
propia cuenta ni restablecerse la contraseña: para eso está cambiarla, que pide la actual.

## Reglas de negocio

| ID | Regla |
|---|---|
| `IDN-R001` | Cada cuenta pertenece a un solo taller y no cambia de taller. |
| `IDN-R002` | El nombre de usuario es único en toda la instalación y no distingue mayúsculas. Una cuenta desactivada conserva el suyo. |
| `IDN-R003` | El `admin` crea cada taller junto con su primer responsable. Después, solo los responsables de ese taller crean cuentas en él, `user` u `owner`. |
| `IDN-R004` | Las cuentas `admin` solo se crean y se recuperan con los comandos del servidor. Ahí también se hace administrador a un responsable activo, que sigue en su taller y con su contraseña. |
| `IDN-R005` | Al crear una cuenta o restablecer su contraseña, el servidor genera una temporal. Se muestra una sola vez, caduca y, hasta cambiarla, solo permite cambiar la contraseña o salir. |
| `IDN-R006` | Un responsable restablece las contraseñas de su taller. El `admin`, además, las de los responsables de otros talleres. Queda anotado en `audit_log`. |
| `IDN-R007` | Restablecer una contraseña, o desactivar una cuenta o un taller, cierra en el acto las sesiones afectadas. Cambiar la propia cierra las de los demás dispositivos. |
| `IDN-R008` | Talleres y cuentas se desactivan, no se borran, y sus datos se conservan. |
| `IDN-R009` | Un acceso fallido responde siempre lo mismo, sea cual sea el motivo. |
| `IDN-R010` | El límite de intentos se cuenta por nombre de usuario, exista o no, y no por dirección IP. |
| `IDN-R011` | El identificador de sesión y el nombre escrito en un acceso fallido solo se guardan como huella, calculada con `SECRET_KEY`. |
| `IDN-R012` | Toda ruta exige sesión salvo las de una lista cerrada. Una ruta nueva nace protegida. |
| `IDN-R013` | Cada acción de administración y su anotación en `audit_log` se guardan juntas o no se guarda ninguna. |
| `IDN-R014` | La sesión se prolonga con el uso y caduca si deja de usarse. |
| `IDN-R015` | De una contraseña se exige longitud, no símbolos. No puede ser la actual ni el nombre de usuario. |
| `IDN-R016` | La API comprueba o guarda dos contraseñas a la vez como mucho. Las demás esperan su turno: no se rechaza a nadie. |
| `IDN-R017` | La aplicación tiene un nombre y, si se quiere, un logo. Son de toda la instalación, no de un taller. Solo los cambia el `admin`, y queda anotado en `audit_log`. |
| `IDN-R018` | El nombre y el logo se ven sin sesión (ADR-0026). Lo que dan esas rutas no dice nada de ningún taller ni de ninguna cuenta. |
| `IDN-R019` | El logo se guarda en PNG, de como mucho 512 px de lado, sin nada más que la imagen. De él sale un icono cuadrado con el logo entero en el centro. No se conserva lo que se envió. |

Seis motivos que no son evidentes:

- **`IDN-R003`.** `SEC-R003` dice que el `admin` crea a los responsables, sin aclarar si solo
  al principio. Si pudiera añadirlos a un taller en marcha, podría crearse una cuenta en él
  y entrar sin que nadie lo notara: `WKS-R005` quedaría en nada.
- **`IDN-R004`.** Solo a un responsable: a un `user` le daría el mando de su taller sin que
  quien lo lleva lo decidiera. Pedido por el propietario el 2026-12-27, para que otra persona
  administre la instalación sin dejar su taller.
- **`IDN-R010`.** La API ve todas las peticiones con la dirección de nginx. Con un límite por
  IP, los fallos de una persona bloquearían a todas.
- **`IDN-R011`.** Las copias de seguridad incluyen estas tablas. Con la huella, quien lea una
  copia no puede hacerse pasar por nadie. El nombre también se protege porque a veces se
  escribe ahí la contraseña por error.
- **`IDN-R016`.** Cada contraseña ocupa 64 MiB mientras se comprueba, también la de un nombre que no
  existe. Sin un tope, cuatro accesos a la vez dejaban sin memoria a una API limitada a 320 MB, y para
  provocarlo no hacía falta tener cuenta. Medido el 2026-12-25.
- **`IDN-R019`.** Un PNG puede decir que mide mucho más de lo que pesa, y abrirlo gasta según lo que
  dice: uno de 160 KB ocupó más de 400 MB (`vehicles_spec.md`). Por eso lo reduce el navegador, y el
  servidor lee el tamaño antes de abrirlo. El PNG conserva la transparencia, que en un logo es lo normal.

## Excepciones a reglas existentes

Decididas por el propietario el 2026-12-22 y recogidas en ADR-0016.

| Regla | Excepción | Motivo |
|---|---|---|
| `WKS-R004` | Al crear una cuenta se sabe si el nombre está ocupado, aunque sea en otro taller. El mensaje no dice en cuál. | Entrar con un nombre corto, sin escribir el taller |
| `WKS-R005` | Con la contraseña temporal de un responsable, el `admin` podría entrar en su taller. | Restablecerla desde la web, sin ir al servidor |

El restablecimiento no pasa inadvertido: la contraseña anterior deja de valer, se cierran
las sesiones del responsable y queda anotado en `audit_log`.

## Invariantes

- Toda cuenta tiene un taller y un rol.
- El taller de una petición sale de la sesión, nunca de sus parámetros (`WKS-R002`).
- Ninguna ruta crea ni modifica una cuenta `admin`, salvo el cambio de la propia contraseña.

## Validaciones

| Campo | Regla | Error |
|---|---|---|
| Nombre de usuario | De 3 a 32 caracteres: letras de la `a` a la `z`, números, punto, guion y guion bajo. Se pasa a minúsculas y se quitan los espacios de los extremos, que el teclado del móvil añade solo | `validation_error` |
| Contraseña | De 12 a 128 caracteres, sin exigir símbolos ni mayúsculas. Distinta de la actual y del nombre de usuario | `validation_error` |
| Nombre del taller | De 1 a 80 caracteres. No se repite | `validation_error`, `conflict` |
| Nombre de la aplicación | De 1 a 40 caracteres, sin saltos de línea. Se quitan los espacios de los extremos | `validation_error` |
| Logo | Un PNG de una sola imagen, que se pueda abrir, sin que ningún lado pase de 512 px. Hasta 1 MB | `validation_error`, `file_too_large` |

La contraseña se normaliza (Unicode NFC) antes de calcular su hash, para que una «ñ» valga lo
mismo desde cualquier teclado.

## Errores esperados

| Código | Cuándo | Qué ve el usuario |
|---|---|---|
| `invalid_credentials` | Cualquier acceso fallido | «Usuario o contraseña incorrectos. Si no la recuerdas, pide que te la restablezcan.» |
| `too_many_attempts` | Desde el quinto fallo seguido | «Demasiados intentos. Vuelve a probar en 4 minutos.» |
| `unauthenticated` | Sin sesión, o ya cerrada | «Tu sesión ha terminado. Vuelve a entrar.» |
| `password_change_required` | Contraseña temporal sin cambiar | «Antes de seguir, cambia la contraseña temporal.» |
| `permission_denied` | Su rol no lo permite | «No tienes permiso para esta operación» |
| `not_found` | Cuenta inexistente o de otro taller | «No se encontró la cuenta» |
| `conflict` | Nombre ocupado | «Ese nombre de usuario no está disponible» |
| `validation_error` | Nombre de la aplicación vacío, demasiado largo o con saltos de línea | «Escribe un nombre de 1 a 40 caracteres, en una sola línea» |
| `validation_error` | El logo no es un PNG que se pueda abrir, o es demasiado grande | «El logo tiene que ser un PNG de como mucho 512 px de lado» |
| `file_too_large` | El logo pasa de 1 MB | «El logo ocupa demasiado. Prueba con una imagen más sencilla» |
| `not_found` | Se pide el logo y no hay | «No hay logo» |

## Valores acordados

| Parámetro | Valor | Motivo |
|---|---|---|
| Duración de la sesión | 30 días sin uso | Se usa desde el móvil en el taller: pedir la contraseña a diario lleva a elegir contraseñas malas |
| Longitud mínima de la contraseña | 12 caracteres | Una frase larga protege más que «Taller1!» y se escribe mejor |
| Validez de la contraseña temporal | 7 días | Da tiempo a entregarla sin dejar una puerta abierta |
| Espera tras el quinto fallo seguido y los siguientes | 1, 2, 4, 8 y 15 minutos. La cuenta se olvida a las 24 horas | Frena a quien prueba contraseñas y apenas molesta a quien se equivoca |
| Argon2id | 64 MiB, 3 pasadas y 4 hilos, los valores de la librería | Es la opción del RFC 9106 para equipos con poca memoria |
| Nombre de la aplicación al instalarla | «Open Garage» | Es el nombre del programa |
| Lado mayor del logo | 512 px | Se ve bien en la pantalla de entrada de un móvil, y es el icono más grande que pide un móvil al instalar una web |
| Peso del logo | 1 MB como mucho | Es el límite de nginx para todo lo que no son documentos |

## Riesgo aceptado

Alguien de la red privada puede hacer esperar a otra persona fallando a propósito con su
nombre. No afecta a quien ya tiene la sesión abierta, y a la pantalla de acceso solo llegan
personas invitadas (ADR-0015).

## Dependencias

- Depende de E1 (`cimientos`).
- Entrega a los demás módulos `Principal` (cuenta, taller y rol de quien hace la petición) y
  `AuditLog`. Ambos viven en `shared/`, porque un contexto no puede importar otro
  (`ARCH-R002`).
- No emite eventos de dominio.

## Hallazgos en el código actual que E2 corrige

- Cinco tests de `test_migrations.py` daban por hecho que la última revisión es `0001` y
  fallaban al añadir la primera tabla, sin que las migraciones tuvieran ningún defecto.
  Ahora usan un historial propio (cambio autorizado, `TEST-R001`).
- `unit_of_work` no reservaba la escritura hasta la primera orden de escribir. Dos
  operaciones simultáneas leían lo mismo y la segunda deshacía lo guardado por la primera:
  con diez a la vez se perdían hasta ocho, y el límite de intentos se podía saltar
  (AC-110). Ahora la reserva al empezar.
- `slowapi` limita por IP de forma predeterminada y no admite esperas crecientes.
  `itsdangerous` firma cookies, y un identificador aleatorio no necesita firma. Ninguna se
  usaba: retiradas.
- Las pruebas leían el `.env` y las variables del equipo donde se ejecutan. Con otros valores
  válidos fallaban seis, y podían llegarles claves reales. Ahora solo usan los suyos.
- El `Makefile` sitúa el comando `backup` dentro del contexto `ops`. Un comando necesita
  `container.py`, que importa todos los contextos, y ahí rompe `ARCH-R002` (comprobado con
  `import-linter`). Los comandos van en `app/cli.py`, junto a `main.py`, y E11 debe hacer lo mismo.

Al implementar E2 cambian también `README.md` (crear el administrador), la estructura de
`CLAUDE.md` (`cli.py`) y la tabla de errores de `cimientos_contracts.md`.

## Preguntas abiertas

- Ninguna.
