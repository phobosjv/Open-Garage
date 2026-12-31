# Spec — `system` (estado del sistema y registro de administración)

- **Contexto:** `ops`. Lee la cola de `jobs` y los nombres de `identity`, `taxonomy` y `vehicles` por sus
  casos de uso públicos (`ARCH-R002`).
- **Épica:** `E11`, parte 5
- **Estado:** aprobada
- **ADRs relacionados:** 0004, 0012, 0019, 0024, 0028

## Propósito

Que quien administra sepa si el servidor está bien sin entrar en él, y se entere cuando algo va mal. Y
que pueda ver qué se ha hecho en la administración, y quién lo hizo.

## Alcance

- La pantalla «Estado del sistema», dentro de «Administración»:
  - el espacio libre de cada disco;
  - la cola de trabajos, con sus fallos y «Reintentar los fallidos»;
  - si el worker y `copias` están en marcha;
  - la versión del servidor y la de la web, y si la base de datos está en su última migración.
- Un aviso en el inicio del `admin` cuando algo va mal.
- El latido del worker y el de `copias`.
- La versión con fecha, en el servidor y en la web.
- La pantalla «Registro de administración», dentro de «Administración».
- Su apartado en el manual de administración.

## Fuera de alcance

- Lo que pasa dentro de cada taller: ni en el estado ni en el registro (`WKS-R005`).
- Cambiar o borrar algo del registro (`DATA-R009`).
- Avisar por correo o por mensaje: el servidor no envía nada.
- Arrancar, parar o reiniciar un servicio desde la web. Se hace en el servidor, y el manual lo cuenta.
- Gráficas de cómo cambia el espacio, o de cuánto tarda cada trabajo.
- La memoria y el procesador del servidor.
- Saber si hay una versión nueva: es de la E12.

## Entidades y ciclo de vida

| Entidad | Descripción | Estados |
|---|---|---|
| Latido | La última vez que un servicio dijo que está en marcha | `running`, `stopped`, `never_seen`, `unknown` |
| Disco | Cada disco distinto donde están la base de datos, los documentos o las copias | `ok`, `low`, `full`, `missing` |
| Versión | La fecha de la entrega instalada, en el servidor y en la web | — |
| Acción de administración | Una anotación de `audit_log` de la lista cerrada (`SYS-R008`) | — |

Un servicio está:

- `running` si su último latido es de hace 3 minutos o menos;
- `stopped` si es de antes;
- `never_seen` si no ha latido nunca;
- `unknown` si no se puede leer dónde late. Es el caso de `copias` cuando falta el disco de las copias,
  donde está su `estado.db`.

Un disco está:

- `missing` si no se encuentra, como el de las copias desenchufado (AC-202 de `ops`);
- `full` con menos de 2 GB libres;
- `low` con menos de 5 GB;
- `ok` con 5 GB o más.

## Quién puede hacer qué

| Qué | `user` | `owner` | `admin` |
|---|---|---|---|
| Ver el estado del sistema | No | No | Sí |
| Reintentar los trabajos fallidos | No | No | Sí |
| Ver el aviso en el inicio | No | No | Sí |
| Ver el registro de administración | No | No | Sí |

## Reglas de negocio

| ID | Regla |
|---|---|
| `SYS-R001` | El estado del sistema, el aviso y el registro de administración son solo del `admin`. |
| `SYS-R002` | El estado no dice nada de ningún taller: ni cuánto tiene cada uno, ni de quién es un trabajo (`JOB-R007`). |
| `SYS-R003` | El worker y `copias` laten cada minuto, aparte de lo que estén haciendo. Sin latido en 3 minutos, ese servicio está parado. Mientras se restaura, el worker no late. |
| `SYS-R004` | De cada disco distinto se dice qué guarda y cuánto le queda libre. Por debajo de 5 GB, queda poco. Por debajo de 2 GB se dice qué deja de funcionar. |
| `SYS-R005` | La versión es la fecha de la entrega instalada, `AAAA.MM.DD`; la segunda del mismo día lleva `.2`. El servidor y la web llevan la misma, y cada entrega que se instala la sube. |
| `SYS-R006` | Si la web y el servidor tienen versiones distintas, se dice: la actualización está a medias. |
| `SYS-R007` | El aviso del inicio sale con un servicio parado, poco espacio, el disco de las copias que no se encuentra o versiones distintas. Los trabajos que fallan se ven solo en la pantalla. |
| `SYS-R008` | El registro de administración enseña solo una lista cerrada de acciones: quién, cuándo, qué y sobre qué, con el nombre que tiene ahora. Nunca algo de dentro de un taller. |
| `SYS-R009` | Desde la web, el registro solo se lee. |

### Por qué

- **`SYS-R002`.** Es la misma frontera que en la pantalla de un taller (`ADM-R003`) y en la cola
  (`JOB-R007`): el `admin` lleva la instalación, no lo que hay dentro de cada taller.
- **`SYS-R003`.** Un hilo aparte late también mientras se prepara un manual de media hora o se sube una
  copia al destino. Si latiera el bucle, el servicio parecería parado justo cuando más trabaja. Tres
  minutos dejan pasar dos latidos perdidos por una base ocupada.
- **`SYS-R004`.** Por debajo de 2 GB la aplicación ya no deja subir documentos, y una copia necesita
  además su propio margen (`OPS-R004`). Avisar solo entonces sería avisar tarde.
- **`SYS-R005`.** Una fecha la entiende cualquiera, y no hace falta llevar la cuenta de números.
- **`SYS-R006`.** La web y el servidor se construyen por separado: se puede actualizar uno y olvidar el
  otro, o que el navegador siga con una web vieja.
- **`SYS-R007`.** Un PDF dañado no se arregla reintentando: con él, el aviso no se quitaría nunca. Los
  fallos de cada documento los ve ya su taller, en su ficha.
- **`SYS-R008`.** `audit_log` anota también lo de dentro de los talleres. Lo que no está en la lista no
  sale, aunque se anote: una acción nueva no se cuela en la web sin decidirlo.

## Lo que guarda cada disco

Los sitios son tres:

- La base de datos, en la carpeta de `DATABASE_PATH`.
- Los documentos, en `STORAGE_ROOT`.
- Las copias, en `BACKUP_TARGET_PATH`.

Dos sitios en el mismo disco salen una sola vez, juntos. Con la instalación de siempre, los tres están en
el mismo.

Por debajo de 2 GB, según lo que guarde:

- **Los documentos:** no se pueden subir más.
- **La base de datos:** la aplicación puede dejar de guardar cambios.
- **Las copias:** puede que la siguiente no quepa.

## El registro de administración

| Acción | Cuándo sale | Sobre qué |
|---|---|---|
| `workshop.created`, `workshop.renamed`, `workshop.deactivated`, `workshop.reactivated` | Siempre | El taller |
| `account.password_reset` | Si la cuenta es de otro taller que el de quien lo hizo, o lo hizo el servidor | La cuenta |
| `account.made_admin` | Siempre | La cuenta |
| `category.created`, `category.renamed`, `category.moved`, `category.deleted` | Siempre | La categoría |
| `vehicle_model.updated`, `vehicle_model.deleted` | Siempre | El modelo |
| `document_settings.changed` | Siempre | Nada |
| `installation.renamed`, `installation.logo_set`, `installation.logo_removed` | Siempre | Nada |
| `jobs.retried` | Siempre | Nada |
| `backup.exported`, `backup.downloaded`, `backup.imported`, `backup.fetched`, `backup.restored` | Siempre | La copia |
| `backup.destination_connected`, `backup.destination_disconnected` | Siempre | El destino |

No salen, aunque estén en `audit_log`:

- Lo de los documentos, los clientes y los coches de un taller.
- Las cuentas que crea un responsable, y las contraseñas que restablece en su taller. Tampoco las que el
  `admin` restablece en el suyo: ahí hace de responsable.
- `account.created`: la del primer responsable va con `workshop.created`.
- `vehicle_model.created`: cualquier cuenta crea modelos (`VEH-R005`).

Quién lo hizo: su nombre de usuario, aunque la cuenta esté desactivada. Lo hecho con las órdenes del
servidor sale como «El servidor».

Sobre qué, con el nombre de ahora:

- Un taller, una categoría: su nombre.
- Una cuenta: su usuario.
- Un modelo: su marca, su modelo y sus años.
- Una copia: la fecha y la hora que lleva en su nombre, en la hora del servidor, aunque ya no exista.
- El destino: su tipo y su servidor, como lo anota `audit_log`.
- Si ya no existe, se dice. Una copia no: su fecha va en su nombre. Lo borrado tampoco: ya lo dice la
  acción.

## Invariantes

- El estado y el registro no dan ningún dato de dentro de un taller.
- Un servicio solo sale en marcha si ha latido en los últimos 3 minutos.
- La versión del servidor y la de la web son la misma en cada commit.

## Casos particulares

- **Una instalación nueva.** Hasta el primer latido, un servicio sale como `never_seen`. Late nada más
  arrancar, así que es un momento.
- **Tras restaurar una copia.** La base trae el latido del worker de cuando se hizo la copia: hasta el
  siguiente, como mucho un minuto, parece parado. Del registro desaparece lo anotado después de esa
  copia, salvo la propia restauración (`OPS-R014`).
- **Una copia de antes de la migración 0015.** Al restaurarla, la base se pone al día y el worker sale
  como `never_seen` hasta que late.
- **Falta el disco de las copias.** Ese disco sale `missing`, `copias` sale `unknown` y el inicio avisa.
- **El `admin` también tiene su taller.** El aviso sale en su inicio, encima de lo de su taller.

## Validaciones

| Campo | Regla | Error |
|---|---|---|
| `limit` del registro | De 1 a 50; 20 si no se dice | `validation_error` |
| `offset` del registro | 0 o más | `validation_error` |

## Errores esperados

| Código | Cuándo | Qué ve el usuario |
|---|---|---|
| 403 `permission_denied` | Lo pide quien no es `admin` | Una página que no existe |
| Sin respuesta | La web no llega al servidor | «No se ha podido mirar el estado», con «Volver a mirar». El inicio no avisa de nada |

## Dependencias

- **`jobs`.** La pantalla usa `GET /api/v1/jobs/summary` y `POST /api/v1/jobs/retries`, que ya existen.
- **`identity`, `taxonomy`, `vehicles`.** Los nombres de talleres, cuentas, categorías y modelos, por sus
  casos de uso públicos.
- **`ops`.** Las copias y el destino, y `estado.db`, donde late `copias`.
- **El worker.** Late en la base principal, en `service_heartbeat`, que llega con la migración 0015.
- **La web.** La versión de la web va en su código, y la compara con la del servidor.

## Orden de construcción

1. La especificación y ADR-0028. **Hecho.**
2. El servidor, en dos piezas:
   1. Los latidos, la versión y `GET /api/v1/system-status`. **Hecho.**
   2. `GET /api/v1/admin-actions`. **Hecho.**
3. La web, en dos piezas:
   1. La pantalla «Estado del sistema» y el aviso en el inicio. **Hecho.**
   2. La pantalla «Registro de administración». **Hecho.**
4. Su apartado en el manual de administración. **Hecho.**

## Preguntas abiertas

- Ninguna.
