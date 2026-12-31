# ADR-0028 — El estado del sistema: latidos, una versión con fecha y el registro de administración

- **Estado:** aceptado
- **Fecha:** 2026-12-31
- **Completa a:** ADR-0004 y ADR-0019, en cómo se sabe que el worker está en marcha, y ADR-0024, en cómo
  se sabe que lo está `copias`. Lo demás de los tres sigue igual.
- **Reglas relacionadas:** `SYS-R001` a `SYS-R009`, `JOB-R007`, `OPS-R009`, `OPS-R011`, `WKS-R005`,
  `ADM-R003`, `DATA-R009`, `ARCH-R004`, `PERS-R002`, `PERS-R004`

## Contexto

La E11 deja para el final la página de estado del sistema: el espacio, la cola de trabajos y los
servicios en marcha (`admin_spec.md`, `ops_spec.md`, `jobs_spec.md`). Y decir si el registro de
`audit_log` se ve desde la web.

El 2026-12-31 el propietario decidió que la pantalla «Estado del sistema» enseñe:

- El espacio libre.
- La cola de trabajos, con «Reintentar los fallidos».
- Si el worker y el servicio de copias están en marcha.
- La versión instalada, y si la base de datos está en su última migración.

Decidió además:

- Avisar también en el inicio del `admin` cuando algo va mal, aunque no entre a mirarlo.
- Que el worker y `copias` den un latido.
- Que la versión sea un número con fecha, escrito en el proyecto.
- Que la web enseñe del registro solo lo que hacen las cuentas de administración.

Lo que había:

- La API ya da al `admin` cuántos trabajos hay en cada estado y por qué fallan, y reintenta los
  fallidos (`JOB-R007`). La web no lo enseña en ningún sitio.
- El espacio libre se mide ya: la API rechaza subir un documento si quedarían menos de 2 GB, y
  `copias` comprueba si cabe cada copia (`OPS-R004`).
- El worker no tiene red (ADR-0019): la API no puede preguntarle. Se hablan solo por la base de datos
  (`ARCH-R004`). `copias` y la API se hablan por `estado.db` (`OPS-R011`).
- Un trabajo puede tardar media hora, y una copia o una subida al destino, más. Mientras tanto, ni el
  worker ni `copias` vuelven a su bucle.
- Nada dice qué versión hay instalada. Se instala con `git clone`, y se actualiza con `git pull` y
  `docker compose up -d --build`. La web y el servidor son imágenes distintas: se puede actualizar una
  sin la otra.
- `audit_log` guarda solo identificadores, y anota también lo que pasa dentro de cada taller: documentos,
  clientes, coches y cuentas.

## Alternativas consideradas

**Cómo saber si un servicio está en marcha.**

- **A1 — Un latido.** Cada servicio apunta la hora cada minuto, desde un hilo aparte, haga lo que haga.
  Directo, y no se equivoca con la cola vacía. Cuesta una escritura por minuto.
- **A2 — Por lo que hacen.** Si hay trabajos pendientes desde hace rato y ninguno en curso, el worker
  está parado. Si la copia diaria lleva más de un día sin hacerse, lo está `copias`. No hace falta nada
  nuevo, pero con la cola vacía no se sabe, y de `copias` se sabe tarde.
- **A3 — Preguntar a Docker.** La API no tiene acceso a Docker, y dárselo sería darle el servidor.

**Cuál es la versión.**

- **B1 — Un número con fecha**, escrito en el proyecto, que sube con cada entrega que se instala.
- **B2 — El commit de git**, pasado a Docker al construir. Exacto, pero alarga la orden de actualizar, y
  si se olvida no hay versión.
- **B3 — Solo la migración de la base de datos.** Solo dice algo cuando una entrega trae migración.

**Qué se ve del registro.**

- **C1 — Nada**, como hasta ahora.
- **C2 — Solo lo de administración**: lo que hace el `admin` como tal y lo que se hace con las órdenes
  del servidor. Nada de dentro de un taller.
- **C3 — Todo**, con lo de los talleres sin decir cuál ni qué. Mucho trabajo para poco.

## Decisión

1. **Se eligen A1, B1 y C2.**
2. **El latido del worker va en la base principal**, en una tabla de una fila por servicio que llega con
   la migración 0015. **El de `copias`, en su `estado.db`**, que pasa a la versión 6: es donde ya
   escribe, y la base principal es la que sustituye al restaurar.
3. **Cada servicio late cada minuto desde un hilo aparte**, en una transacción corta (`PERS-R002`),
   también mientras prepara un documento o hace una copia. Sin latido en 3 minutos, ese servicio está
   parado.
4. **Mientras se restaura, el worker no late**: no se escribe en la base que se va a sustituir
   (`OPS-R009`). La web está entonces en mantenimiento, y nadie ve el estado.
5. **La versión es la fecha de la entrega**, `AAAA.MM.DD`. Si hay dos el mismo día, la segunda lleva
   `.2`. Se escribe en `backend/src/app/version.py` y en `frontend/src/version.ts`, y una prueba
   comprueba que son la misma. `pyproject.toml` y `package.json` siguen en `0.1.0`: no son la versión de
   la aplicación.
6. **Si la web y el servidor tienen versiones distintas, se avisa.** Es una actualización a medias.
7. **El registro de administración es una lista cerrada de acciones**, la misma en el servidor y en la
   web. Lo nuevo que se anote en `audit_log` no sale hasta que se añada a esa lista.

## Consecuencias

**Positivas**

- El `admin` sabe si el servidor está bien sin entrar en él, y se entera de lo grave en su inicio.
- Una actualización a medias, o una que no ha entrado, se ve.
- Se puede saber quién creó un taller, restauró una copia o cambió el logo, sin ver nada de los talleres.

**Negativas y deuda aceptada**

- Una escritura por minuto en la base principal, y otra en `estado.db`. Son unas filas, y SQLite en
  WAL las lleva sin notarse.
- Tras restaurar, el latido del worker vuelve a ser el de la copia hasta que late otra vez: como mucho
  un minuto parece parado.
- Hay que acordarse de subir la versión al instalar. Si se olvida, la pantalla enseña la anterior.
- Las copias de seguridad llevan el último latido del worker. No dice nada de nadie.
- Lo que el registro enseña sale con el nombre que tiene ahora: un taller renombrado sale con el nombre
  nuevo también en lo anterior.

**Cuándo reconsiderar esta decisión**

- Si hay más de un worker: cada uno tendría que latir con su nombre.
- Si se pide enseñar en la web algo de dentro de los talleres.
- Si se publica la aplicación con versiones numeradas de otra forma.

## Cambios en las reglas al aceptarla

- Nuevo módulo `system`, con `SYS-R001` a `SYS-R009` (`system_spec.md`).
- `admin_spec.md`: la parte 5 es el estado del sistema y el registro de administración, que deja de
  estar fuera de alcance.
- `ops_spec.md` y `jobs_spec.md` apuntan a `system_spec.md` para lo que dejaban pendiente.
