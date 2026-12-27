# ADR-0025 — El destino de las copias fuera del servidor se elige en «Administración»: S3 o SFTP

- **Estado:** aceptado
- **Fecha:** 2026-12-27
- **Sustituye en parte a:** ADR-0024, en sus puntos 3, 5 y 10: el espejo en Google Drive, dónde vive su
  permiso y el acceso propio de Google. Lo demás de ADR-0024 sigue igual.
- **Reglas relacionadas:** `SEC-R015`, `OPS-R005`, `OPS-R006`, `OPS-R007`, `OPS-R012`, `OPS-R014`,
  `DATA-R014`, `FND-R006`, `ARCH-R003`

## Contexto

ADR-0024 decidió subir las copias, cifradas, a Google Drive. El 2026-12-27, al preparar el acceso
propio de Google, el propietario se encontró con esto:

- Hay que crear un proyecto en Google Cloud, una pantalla de consentimiento y un cliente OAuth, y
  publicar la aplicación. Si se queda «en pruebas», el permiso caduca a los 7 días.
- Al publicarla, la consola pedía un dominio, y esta instalación no lo tiene: se usa en la red local y
  por Tailscale (ADR-0015).
- El permiso se da en un navegador, Google lo renueva y lo puede retirar. Por eso ADR-0024 lo guardaba en
  un fichero que `copias` reescribe (punto 5).

Preguntó si había algo más sencillo e igual de seguro. Después pidió elegir la nube desde
«Administración», entre varias opciones, como hace otro de sus proyectos.

Lo que ya había y no cambia:

- Todo lo que sale del servidor va cifrado con `BACKUP_ENCRYPTION_KEY`, nombres incluidos (`OPS-R005`).
  El servicio solo guarda contenido ilegible: que los datos no se lean no depende de él.
- Al destino se sube copiando lo nuevo, y allí solo se borra lo que rota en el servidor (`OPS-R006`).
- Lo hace rclone, en el servicio `copias`, detrás de un puerto (`ARCH-R003`).
- Las claves viven en `.env` (`SEC-R015`), y la aplicación no escribe en `.env`.

Lo que decían los servicios ese día:

- **Backblaze B2:** los primeros 10 GB, gratis; después, 6,95 $ por TB al mes. Se conecta con un
  *bucket* y una clave limitada a él, que no caduca. Si no se le dice otra cosa, guarda las versiones
  anteriores de lo que se borra.
- **Hetzner Storage Box:** 1 TB por unos 3,20 € al mes, sin IVA, en la UE. Se entra por SFTP con
  usuario y contraseña.
- **Dropbox y OneDrive:** como Drive, se conectan con un permiso que se da en el navegador.

## Alternativas consideradas

### Qué servicios

**A — Seguir con Google Drive.** Es gratis dentro de los 15 GB de la cuenta. Pero conectarlo cuesta,
el permiso se renueva y se puede retirar, y la consola de Google pone pegas a una aplicación sin dominio.

**B — Una lista de marcas:** Backblaze B2, Cloudflare R2, Wasabi, Hetzner… Un formulario por marca.
Cada marca nueva pide código, aunque la mayoría hablan el mismo idioma.

**C — Dos tipos de conexión: S3 y SFTP.** Por S3 se llega a Backblaze B2, Cloudflare R2, Wasabi,
IDrive e2 o un NAS con MinIO. Por SFTP, a una Hetzner Storage Box, a un NAS de casa o a otro ordenador.
Son dos formularios, y en ninguno hay un permiso que caduque.

**D — Pegar una configuración de rclone cualquiera.** Llega a todo. Pero con algunas opciones rclone
ejecuta programas en el servidor, y la aplicación no puede saber si una configuración pegada es segura.

### Dónde viven los datos de acceso

**E — En `.env`.** Cumple `SEC-R015` a la letra, y ahora funcionaría, porque nada se renueva. Pero
entonces el destino no se elige desde la web, que es lo que se pidió: la aplicación no escribe en `.env`.

**F — En la base de datos.** Viajarían en cada copia, también en las que se suben al propio destino, y
van contra `SEC-R015`.

**G — En un fichero propio del servidor**, como el permiso de Drive en ADR-0024. Queda fuera de la base
de datos, de las copias y de los registros. La API lo escribe y nunca lo devuelve.

## Decisión

**C y G.**

1. **Dos tipos de destino, S3 y SFTP, y uno activo cada vez.** Lo elige y lo configura el `admin` en
   «Copias de seguridad», dentro de «Administración». Sin destino, todo sigue como hasta ahora: las
   copias se hacen en el servidor y se exportan (`OPS-R012`).
2. **Lo que se escribe**, de una lista cerrada de datos:
   - **S3:** la dirección del servicio, que empieza por `https://`; la región, si el servicio la pide;
     el *bucket*, y la clave con su secreto. El *bucket* lo crea quien administra: la aplicación no
     crea *buckets*.
   - **SFTP:** el servidor, el puerto, el usuario, la contraseña, la carpeta y la huella del servidor,
     la que da `ssh-keyscan`. Sin huella no se conecta: es lo que impide que otro se haga pasar por el
     servidor y se quede con la contraseña.

   Con esos datos, la aplicación prepara la configuración de rclone. Nunca se pega una (D).
3. **Los datos de acceso, en un fichero propio del servidor** (G), en `./data/secretos/`, que solo lee
   su dueño. No van en la base de datos, ni en las copias, ni en los registros, ni en las respuestas de
   la API, ni vuelven al navegador después de enviarlos. Es la excepción a `SEC-R015` que ADR-0024 hizo
   para el permiso de Drive, ahora para estos datos. Para cambiar uno, se escriben todos otra vez.
4. **Se prueba antes de darlo por bueno.** Al guardar un destino, `copias` escribe, lee y borra un
   fichero de prueba en su carpeta. Si va, sustituye al que había. Si no, se borra lo guardado, el que
   había sigue igual y el panel dice el motivo.
5. **Cambiar de destino no mueve nada.** El nuevo empieza vacío, y la siguiente subida le manda todas
   las copias del servidor. Lo que se subió al anterior se queda allí y la aplicación deja de verlo. Se
   recupera con rclone y la clave, como cuenta el manual.
6. **Lo demás, como decía ADR-0024 para Drive.** Va cifrado con el `crypt` de rclone, nombres incluidos,
   en `open-garage-exportaciones/<huella de la clave>/`, dentro del *bucket* o de la carpeta. Se sube
   con `rclone copy`, nunca con `sync`. En el destino solo se borra lo que la rotación ha quitado en el
   servidor, por su nombre exacto. `copias` puede salir a internet y no recibe nada de fuera
   (`FND-R006`).
7. **Drive, OneDrive y Dropbox quedan para más adelante**, como un tercer tipo: el que se conecta con un
   permiso del navegador. Si llega, lo hará con su propio ADR, que puede retomar los puntos 5 y 10 de
   ADR-0024.

## Consecuencias

**Positivas**

- Conectar es escribir unos datos en el panel. No hay proyecto en Google Cloud, ni pantalla de
  consentimiento, ni dominio, ni permiso que caduque.
- Se elige dónde: un servicio gratis o de pago, en la UE, o un disco propio en otra casa.
- La clave de S3 puede limitarse a su *bucket*: quien entre en el servidor no alcanza nada más de la
  cuenta.
- Ni el servicio ni quien entre en la cuenta puede leer los datos, como hasta ahora.
- Menos código que con Drive: nada que renovar, y ninguna ventana para pegar un permiso.

**Negativas y deuda aceptada**

- **Que lo borrado desaparezca del todo depende del servicio.** Algunos guardan las versiones anteriores
  de lo que se borra, como Backblaze B2 si no se le dice otra cosa, y una Storage Box puede guardar
  instantáneas. Entonces un cliente borrado seguiría allí, cifrado, más de 14 días (`DATA-R014`). El
  manual dice cómo dejar solo la última versión. La aplicación no lo puede comprobar en todos los
  servicios.
- Algunos servicios cuestan dinero.
- Los datos de acceso en un fichero siguen siendo una excepción a `SEC-R015`. Quien entre en el
  servidor puede leerlos. Ya podría leer los datos de todos modos.
- SFTP, solo con contraseña. Con una clave SSH sería más seguro: queda para cuando se pida.
- Dar de alta el servicio y sacar la huella del servidor se hace fuera de la aplicación. El manual de
  administración lo cuenta para Backblaze B2 y para una Hetzner Storage Box.

**Cuándo reconsiderar esta decisión**

- Si se pide un servicio que no habla S3 ni SFTP.
- Si se quieren dos destinos a la vez.
- Si los servicios dejan de dar claves que no caducan.

## Cambios en las reglas al aceptarla

- `SEC-R015`: la excepción del permiso de Drive pasa a ser la de los datos de acceso del destino.
- `OPS-R006`, `OPS-R007`, `OPS-R012` y `OPS-R014` dejan de nombrar Drive: valen para el destino que
  haya. Llega `OPS-R015`: un destino nuevo se prueba antes de sustituir al anterior (punto 4).
- El estado de ADR-0024 dice que esta lo sustituye en parte.
