# Criterios de aceptación — `system` (estado del sistema y registro de administración)

> Fuente de verdad de los tests (`TEST-R002`). Se escriben antes del código y no se
> modifican para que pasen (`TEST-R001`).

Salvo que se diga otra cosa:

- El reloj es simulado: ninguna prueba espera de verdad 3 minutos.
- El espacio de los discos se simula con un `Disks` falso, que pasa la misma suite de contrato que el
  de verdad (`TEST-R005`). Ninguna prueba llena un disco.
- Las bases de datos y las carpetas son temporales y reales (`TEST-R004`). Los datos son inventados.

## Camino feliz

### AC-001 — Todo bien
- **Dado** que el worker y `copias` han latido hace un minuto, que hay 40 GB libres y que la base está en
  su última migración
- **Cuando** el `admin` abre «Estado del sistema»
- **Entonces** ve el disco con lo que guarda, lo libre y el total; los dos servicios «En marcha»; la
  cola; la versión del servidor y la de la web, iguales; y «Base de datos al día». Arriba no hay nada que
  vaya mal.

### AC-002 — Reintentar los fallidos
- **Dado** dos trabajos fallidos, uno por un fichero dañado y otro por falta de espacio
- **Cuando** el `admin` pulsa «Reintentar los fallidos»
- **Entonces** los dos vuelven a la cola, la pantalla enseña la cola nueva y queda anotado
  `jobs.retried`. Sin fallidos, el botón no se puede pulsar.

### AC-003 — El worker late
- **Dado** el worker recién arrancado
- **Cuando** pasa un minuto, y luego prepara un documento que tarda 10 minutos
- **Entonces** ha latido al arrancar y cada minuto, también mientras preparaba el documento, y siempre
  sale «En marcha».

### AC-004 — `copias` late
- **Dado** `copias` haciendo una copia que tarda 10 minutos
- **Cuando** se mira el estado en ese tiempo
- **Entonces** sale «En marcha»: late en `estado.db` cada minuto, aparte de la copia.

### AC-005 — El registro de administración
- **Dado** que el `admin` crea un taller, cambia el logo, restablece la contraseña de un responsable de
  otro taller y restaura una copia
- **Cuando** abre «Registro de administración»
- **Entonces** salen las cuatro, la más reciente primero, con su fecha, su usuario, lo que hizo y sobre
  qué: el nombre del taller, el usuario del responsable y la fecha de la copia.

### AC-006 — La misma versión
- **Dado** el código de un commit cualquiera
- **Cuando** se comparan `backend/src/app/version.py` y `frontend/src/version.ts`
- **Entonces** dicen lo mismo, con la forma `AAAA.MM.DD` o `AAAA.MM.DD.2`.

## Casos límite

### AC-101 — Un servicio parado
- **Dado** que el worker latió por última vez hace 4 minutos
- **Cuando** el `admin` mira el estado
- **Entonces** sale parado desde la hora de ese latido, arriba dice que no se están preparando los
  documentos, y en su inicio sale el aviso. Con un latido de hace 3 minutos justos, sigue «En marcha».

### AC-102 — Un servicio que no ha latido nunca
- **Dado** una base sin ningún latido del worker
- **Cuando** se mira el estado
- **Entonces** sale «No ha arrancado nunca», y el inicio avisa.

### AC-103 — Varios sitios en el mismo disco
- **Dado** que la base de datos y los documentos están en un disco, y las copias en otro
- **Cuando** se mira el estado
- **Entonces** salen dos discos: uno con la base de datos y los documentos, y otro con las copias. Con
  los tres en el mismo, sale uno solo.

### AC-104 — Queda poco espacio
- **Dado** que en el disco de los documentos quedan 4 GB
- **Cuando** se mira el estado
- **Entonces** ese disco sale `low`, dice que queda poco, y el inicio avisa. Con 1,5 GB sale `full` y
  dice que ya no se pueden subir documentos. En el de las copias dice que la siguiente puede no caber.
  Con 5 GB justos, `ok`.

### AC-105 — Versiones distintas
- **Dado** un servidor con la versión `2026.12.31` y una web con la `2026.12.30`
- **Cuando** el `admin` abre su inicio y el estado
- **Entonces** los dos dicen que la web y el servidor no son de la misma versión, y que hay que terminar
  la actualización.

### AC-106 — Lo de los talleres no sale en el registro
- **Dado** que un responsable crea una cuenta, restablece la contraseña de otra de su taller, borra un
  documento y un cliente, y crea un modelo; y que el `admin` restablece la de una cuenta de su propio
  taller
- **Cuando** el `admin` abre el registro
- **Entonces** no sale nada de eso, y `total` no lo cuenta.

### AC-107 — Con el nombre de ahora, y lo que ya no existe
- **Dado** un taller creado y luego renombrado, y una categoría creada y luego borrada
- **Cuando** se mira el registro
- **Entonces** las dos líneas del taller llevan su nombre de ahora. La de crear la categoría dice que ya
  no existe, y la de borrarla, «Borró una categoría».

### AC-108 — Lo hecho desde el servidor
- **Dado** `create-admin`, `reset-admin-password` y `grant-admin`
- **Cuando** se mira el registro
- **Entonces** salen como hechas por «El servidor»: el taller creado, la contraseña restablecida y la
  cuenta hecha administrador.

### AC-109 — Los trabajos que fallan no avisan en el inicio
- **Dado** que todo está bien salvo un trabajo fallido por un PDF con contraseña
- **Cuando** el `admin` abre su inicio
- **Entonces** no hay aviso. En «Estado del sistema» sí sale el fallido, con «El PDF tiene contraseña».

### AC-110 — Tras restaurar una copia
- **Dado** que se acaba de restaurar una copia de hace dos días
- **Cuando** se mira el estado y el registro
- **Entonces** el worker vuelve a «En marcha» en cuanto late, en menos de un minuto; y el registro tiene
  la restauración, pero no lo que se hizo después de esa copia.

### AC-111 — De 20 en 20
- **Dado** 45 acciones de administración
- **Cuando** se abre el registro y se pulsa «Ver más» dos veces
- **Entonces** salen 20, luego 40 y luego las 45, y «Ver más» desaparece. `limit=51` responde 422.

### AC-112 — El worker no late mientras se restaura
- **Dado** el mantenimiento de una restauración puesto
- **Cuando** pasan dos minutos
- **Entonces** el worker no escribe ningún latido en la base. Al quitarlo, late otra vez.

## Casos de error

### AC-201 — Falta el disco de las copias
- **Dado** que el disco de las copias no se encuentra
- **Cuando** se mira el estado
- **Entonces** ese disco sale «No se encuentra», `copias` sale «No se sabe: falta el disco de las
  copias», y el inicio avisa. Mirarlo no crea ninguna carpeta.

### AC-202 — Sin respuesta del servidor
- **Dado** que la web no llega al servidor
- **Cuando** el `admin` abre el estado, o su inicio
- **Entonces** el estado dice que no se ha podido mirar, con «Volver a mirar»; el inicio no avisa de
  nada.

### AC-203 — Un latido que falla
- **Dado** la base ocupada justo al latir
- **Cuando** el worker intenta latir
- **Entonces** lo anota en su registro, sigue con lo que hacía, y late en el minuto siguiente.

## Seguridad

### AC-301 — Solo el administrador
- **Dado** un `owner` y un `user`
- **Cuando** piden `GET /api/v1/system-status` o `GET /api/v1/admin-actions`
- **Entonces** responden 403 `permission_denied`. En la web, las dos direcciones son las de una página
  que no existe, y en su inicio no hay aviso.

### AC-302 — Nada de dentro de los talleres
- **Dado** varios talleres con documentos, coches y clientes
- **Cuando** el `admin` pide el estado y el registro
- **Entonces** ninguna respuesta lleva un título de documento, una matrícula, un VIN, un cliente, ni
  cuánto tiene cada taller.

### AC-303 — El registro no se cambia
- **Dado** el `admin`
- **Cuando** intenta cambiar o borrar una acción del registro
- **Entonces** no hay ninguna ruta para hacerlo.

## Degradación

### AC-311 — Sin IA
- **Dado** `LLM_ENABLED=false`
- **Cuando** se usa el estado y el registro
- **Entonces** funcionan igual.

### AC-312 — Sin internet
- **Dado** que el servidor no tiene salida a internet
- **Cuando** se mira el estado
- **Entonces** funciona igual: no mira nada fuera del servidor.

## Las pantallas

### AC-401 — «Administración»
- **Dado** el `admin`
- **Cuando** abre «Administración»
- **Entonces** ve, en orden: Talleres, Estado del sistema, Copias de seguridad, Nombre y logo, Registro
  de administración y el manual.

### AC-402 — El aviso lleva al estado
- **Dado** el worker parado
- **Cuando** el `admin` pulsa el aviso de su inicio
- **Entonces** llega a «Estado del sistema», donde ese problema sale arriba.

### AC-403 — Volver a mirar
- **Dado** el worker parado y el estado abierto
- **Cuando** el worker vuelve a latir y el `admin` pulsa «Volver a mirar»
- **Entonces** sale «En marcha» y arriba ya no dice nada.

### AC-404 — Solo con el teclado y con un lector de pantalla
- **Dado** las dos pantallas y el aviso
- **Cuando** se recorren con el teclado y con un lector de pantalla
- **Entonces** todo se alcanza y se entiende: cada parte con su título, el estado de cada servicio y
  cada disco en palabras, no solo en color, y lo que va mal anunciado al cargar.

### AC-405 — Textos largos en un móvil
- **Dado** un taller con un nombre de 60 letras y un modelo con un nombre largo en el registro
- **Cuando** se ven en un móvil de 390 px
- **Entonces** nada se sale de la pantalla.

## Trazabilidad

| Criterio | Regla que verifica |
|---|---|
| AC-001 | `SYS-R003`, `SYS-R004`, `SYS-R005` |
| AC-002 | `JOB-R007` |
| AC-003, AC-004 | `SYS-R003` |
| AC-005 | `SYS-R008` |
| AC-006 | `SYS-R005` |
| AC-101, AC-102 | `SYS-R003`, `SYS-R007` |
| AC-103, AC-104 | `SYS-R004`, `SYS-R007` |
| AC-105 | `SYS-R006`, `SYS-R007` |
| AC-106 | `SYS-R008`, `WKS-R005` |
| AC-107, AC-108 | `SYS-R008` |
| AC-109 | `SYS-R007` |
| AC-110 | `SYS-R003`, `OPS-R014` |
| AC-111 | `API-R004` |
| AC-112 | `SYS-R003`, `OPS-R009` |
| AC-201 | `SYS-R004`, `SYS-R007` |
| AC-202 | `SYS-R007` |
| AC-203 | `SYS-R003` |
| AC-301 | `SYS-R001` |
| AC-302 | `SYS-R002`, `SYS-R008`, `WKS-R005` |
| AC-303 | `SYS-R009`, `DATA-R009` |
| AC-311, AC-312 | — |
| AC-401 a AC-405 | `SYS-R001`, `SYS-R007` |
