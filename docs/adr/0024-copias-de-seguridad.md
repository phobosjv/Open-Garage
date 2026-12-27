# ADR-0024 — Copias de seguridad: cada día en el servidor, exportables y con espejo cifrado en Google Drive

- **Estado:** aceptado; sustituido parcialmente por ADR-0025 (destino de las copias)
- **Fecha:** 2026-12-26
- **Reglas relacionadas:** `DATA-R005`, `DATA-R008`, `DATA-R009`, `DATA-R014`, `SEC-R015`, `WKS-R005`,
  `FND-R006`, `ARCH-R003`, `ARCH-R004`
- **Nota:** corregido el mismo día, antes de guardarse y con permiso del propietario: los encargos no van
  por la cola de trabajos, y Drive se conecta con un acceso propio y el permiso más pequeño.

## Contexto

En el servidor ya hay datos reales de cuatro talleres. Hoy solo se copia sola la base de datos, antes de
cada migración. Lo demás se copia a mano (`sudo cp -a data …`), y nadie lo hace cada día. Si el disco
falla, se pierde todo. El 2026-12-26 los datos ocupaban 110 MB y el disco tenía 51 GB libres.

El propietario pidió ese día:

- Una copia cada día en el servidor. Se guardan las 7 últimas y, además, una de hace entre 8 y 14 días.
- Exportar una copia desde la web, e importarla si hace falta.
- Un espejo en Google Drive, como ya hace otro de sus proyectos con rclone.
- Que lo que sale del servidor vaya cifrado, también lo que se exporta, con la misma clave.
- Conectar Drive pegando en el panel el permiso que da `rclone authorize "drive"` en su ordenador.
- Importar desde la web, con seguros.

Restricciones que ya había:

- Una copia lleva siempre la base de datos y los ficheros (`DATA-R008`).
- Lleva datos personales, y ADR-0013 pide guardarla en un sitio de confianza.
- Las claves viven solo en `.env` (`SEC-R015`).
- El `admin` no ve desde la web los datos de otros talleres (`WKS-R005`). ADR-0012 ya reconoce que quien
  administra el servidor puede leer las copias.
- No se borra nada solo (`DATA-R005`). La copia previa a cada migración ya es una excepción de hecho: se
  guardan las últimas y las demás se borran.
- El worker no tiene red, porque abre ficheros que no son de fiar (ADR-0019).
- El servidor tiene poca memoria y la comparte (ADR-0017).
- La aplicación funciona sin internet.
- La cola de trabajos es solo de documentos: todo trabajo es de uno que existe (`jobs`). Y está en la
  base de datos, que es lo que se sustituye al restaurar.

Lo que dice la documentación de rclone y de Google, leída ese día:

- rclone deja de ofrecer en 2026 su acceso compartido a Google Drive. Cada uno tiene que crear el suyo
  en Google Cloud, y publicarlo: si se queda «en pruebas», el permiso caduca a los 7 días.
- Con el permiso `drive.file`, que Google clasifica como no sensible, rclone solo ve lo que crea él
  mismo. Una carpeta creada a mano en Drive no la ve.

## Alternativas consideradas

### Dónde se guarda fuera del servidor

**A — En ningún sitio: se descargan a mano.** Nada sale del servidor. Pero depende de que alguien se
acuerde, y la copia diaria sigue en el mismo disco que los datos.

**B — En Drive, sin cifrar.** Es lo que hace el otro proyecto. Se abre desde cualquier sitio. Pero Google,
y cualquiera que entre en la cuenta, lee los datos de todos los talleres: teléfonos de clientes,
matrículas y documentos privados.

**C — En Drive, cifrado antes de salir.** Drive solo guarda contenido ilegible, nombres incluidos. Sin la
clave no se recupera nada, así que hay que guardarla fuera del servidor.

### Dónde vive el permiso de Drive

**D — En `.env`.** Cumple `SEC-R015` a la letra, pero no funciona: Google lo renueva cada hora, rclone
tiene que reescribirlo, y la aplicación no escribe en `.env`.

**E — En la base de datos, cifrado.** Es lo que hace el otro proyecto. Va contra `SEC-R015` y viajaría en
cada copia.

**F — En un fichero propio del servidor.** Queda fuera de la base de datos, de las copias y de los
registros, y solo lo lee su dueño. Se pega en el panel y la API lo escribe, pero nunca lo devuelve.

### Quién hace las copias

**G — La API.** Es lo que hace el otro proyecto. Pero mezcla tareas de minutos con el proceso que
atiende la web, y la API se pararía al restaurar.

**H — El worker.** Tiene acceso a todo, pero no tiene red a propósito: no podría subir a Drive.

**I — Un servicio nuevo, `copias`.** Usa la misma imagen que la API y el worker, con rclone añadido.
Tiene salida a internet y ninguna entrada (`FND-R006`), con un tope de memoria. Recibe los encargos por
un registro propio, junto a las copias (`ARCH-R004`). Es un proceso más, que casi siempre espera.

## Decisión

**C, F e I.** El propietario eligió C y F. I es lo que permite C sin dar red al worker ni cargar la API.

1. **Copia diaria en el servidor.** La hace `copias` a las 3:00, en `BACKUP_TARGET_PATH`, que puede
   estar en otro disco. La base de datos se copia con la copia en caliente de SQLite. Los documentos no
   cambian nunca, así que cada uno se copia una sola vez. Cada copia es su base de datos más la lista de
   ficheros que usa: cumple `DATA-R008` sin repetir los documentos en cada copia.
2. **Retención: 7 diarias y 1 semanal.** Al rotar se borran las copias que sobran y los ficheros que ya
   no usa ninguna. Es una excepción a `DATA-R005`, como la copia previa a las migraciones.
3. **Espejo en Drive, cifrado por rclone.** Lo que sube va cifrado con su sistema `crypt`, nombres
   incluidos. Se sube con `rclone copy` y nunca con `sync`, así que vaciar la carpeta local no borra
   nada en Drive. En Drive solo se borran las copias que la rotación ha quitado en el servidor, por su
   nombre exacto, sin pasar por la papelera de Drive. Así, un cliente borrado desaparece de Drive en
   14 días como mucho, igual que en el servidor (`DATA-R014`, ADR-0013).
4. **Una sola clave de cifrado**, `BACKUP_ENCRYPTION_KEY`, en `.env` (`SEC-R015`). Se crea al instalar, y
   el manual de administración explica cómo guardarla en papel. El panel dice si hay clave, nunca cuál.
   Sirve para Drive y para lo exportado, y con ella rclone abre las copias en cualquier ordenador, sin la
   aplicación.
5. **El permiso de Drive**, en un fichero propio del servidor (F). Es una excepción a `SEC-R015`, que
   dice «solo en `.env`». Se mantienen sus demás garantías: no está en la base de datos, ni en las
   copias, ni en los registros, ni en las respuestas de la API, ni en el navegador después de pegarlo.
6. **Exportar**, solo el `admin`: una copia completa, cifrada con esa clave, que se descarga. Es una
   excepción a `WKS-R005`, porque lleva todos los talleres. Lo que ya podía hacer quien administra el
   servidor, ahora se hace desde la web, queda en `audit_log` (`DATA-R009`) y sale cifrado.
7. **Importar o restaurar**, solo el `admin`, desde un fichero exportado, una copia del servidor o una de
   Drive. Pide otra vez su contraseña y una confirmación escrita, y antes hace una copia de lo que hay.
   Comprueba el fichero antes de tocar nada. Mientras dura, la web dice que está en mantenimiento.
   Después pone la base de datos al día y todos vuelven a entrar. Queda en `audit_log`.
8. **Sin internet, o sin Drive conectado,** la copia diaria se hace igual. El panel muestra la última
   subida y el último error. Nada de esto para la aplicación.
9. **El estado y los encargos de las copias viven junto a ellas**, en `BACKUP_TARGET_PATH`, fuera de la
   base de datos principal. La API deja ahí lo que pide el panel y `copias` lo atiende. Si estuvieran en
   la base de datos, restaurar se llevaría por delante el propio encargo de restaurar, y la lista de
   copias volvería a la del día de la copia.
10. **Drive se conecta con un acceso propio de Google**, publicado, y el permiso `drive.file`: rclone
    solo ve y toca lo que sube él, nada más del Drive del propietario. La carpeta,
    `open-garage-exportaciones`, la crea la aplicación.

## Consecuencias

**Positivas**

- Hay copia cada día sin que nadie se acuerde, y aguanta un disco roto (Drive) y un error de hace hasta
  dos semanas.
- Ni Google ni quien entre en la cuenta puede leer los datos.
- Un servidor perdido se recupera en otro equipo: la aplicación, la clave en `.env` y una copia de Drive o
  un fichero exportado.
- Ocupa poco más que los datos, porque los documentos no se repiten.

**Negativas y deuda aceptada**

- **Sin la clave no se recupera nada** de Drive ni de lo exportado. Hay que guardarla fuera del servidor,
  y el manual lo dirá en grande.
- Los datos de todos los talleres salen del servidor a la cuenta de Google del propietario, aunque vayan
  cifrados. ADR-0012 ya pedía decírselo a quienes la usan: el manual de administración lo recordará.
- Un servicio más, con su memoria y una imagen con rclone.
- El permiso de Drive en un fichero es una excepción a `SEC-R015`. Si alguien entra en el servidor, puede
  leerlo. Ya podría leer los datos de todos modos.
- Restaurar sustituye los datos de todos los talleres. Para deshacerlo, está la copia previa.
- Si `BACKUP_TARGET_PATH` está en el mismo disco, la copia diaria no aguanta un disco roto: solo Drive.
- Conectar Drive la primera vez cuesta: hay que crear y publicar el acceso en Google Cloud. El manual de
  administración lo cuenta paso a paso.
- Si se cambia ese acceso por otro, la aplicación deja de ver las copias que subió con el anterior.
  Siguen en Drive: se descargan desde la web de Drive y se abren con rclone y la clave.

**Cuándo reconsiderar esta decisión**

- Si los documentos no caben en el espacio libre de Drive.
- Si un taller pide su propia copia o llevarse sus datos a otra instalación (ya lo prevé ADR-0012).
- Si Google cambia cómo se autoriza a rclone, o el permiso deja de renovarse solo.
- Si el servidor pasa a tener un segundo disco: entonces la copia diaria va ahí.

## Cambios en las reglas al aceptarla

- `SEC-R015`: excepción para el permiso de Drive (punto 5).
- `WKS-R005`: excepción para exportar e importar (puntos 6 y 7).
- `DATA-R005`: excepción para la rotación de copias (punto 2).
- Las reglas propias de las copias (`OPS-R0NN`) irán en la especificación `ops`.
