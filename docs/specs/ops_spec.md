# Spec — `ops` (copias de seguridad)

- **Contexto:** `ops`
- **Épica:** `E11`, parte 4: las copias. El estado del sistema es la parte 5, en
  [`system_spec.md`](system_spec.md).
- **Estado:** borrador
- **ADRs relacionados:** 0002, 0003, 0012, 0013, 0017, 0019, 0024, 0025

## Propósito

Que no se pierda nada aunque se rompa el disco o alguien se equivoque, sin que nadie tenga que
acordarse de copiar. Y poder llevarse la instalación entera a otro equipo.

## Alcance

- Una copia cada día a las 3:00, en el servidor, y otra cuando la pida el `admin`.
- Guardar las de la última semana y una de la anterior, y borrar las demás.
- Un espejo cifrado fuera del servidor, en un servicio S3 o SFTP que elige el `admin` (ADR-0025):
  configurarlo, subir solo y cuando se pida, ver lo que hay allí y traer una copia al servidor.
- Exportar una copia cifrada para descargarla, e importar una.
- Restaurar una copia, con seguros.
- La pantalla «Copias de seguridad», dentro de «Administración».
- El servicio `copias` en `docker-compose.yml`.
- Un capítulo en el manual de administración: guardar la clave, dar de alta el destino en Backblaze B2
  o en una Hetzner Storage Box, restaurar y recuperar la instalación en otro equipo.

## Fuera de alcance

- El estado del sistema: espacio, cola de trabajos y servicios en marcha. Está en
  [`system_spec.md`](system_spec.md).
- Copias de un solo taller, o que un taller se lleve sus datos (ADR-0012).
- Destinos que se conectan con un permiso del navegador: Google Drive, OneDrive o Dropbox (ADR-0025).
- Dos destinos a la vez.
- Entrar por SFTP con una clave SSH: solo con contraseña.
- Avisar por correo o por mensaje de que algo ha fallado: el servidor no envía nada.
- Cambiar desde la web la hora, la retención o la clave. La hora y la clave van en `.env`; la retención
  es fija (`OPS-R002`).
- Copiar `.env`, los datos de acceso del destino, los certificados o el código. No van en la copia, a
  propósito.

## Entidades y ciclo de vida

| Entidad | Qué es | Estados |
|---|---|---|
| Copia | La base de datos de un momento y la lista de ficheros que usaba, con el contenido de cada uno | Haciéndose, hecha. Una que falla no deja nada |
| Encargo | Algo que pide la web a `copias`: hacer una copia, subir al destino, exportar, importar, traer del destino, conectar un destino o restaurar | Pendiente, en curso, hecho o fallido |
| Destino | Dónde se suben las copias fuera del servidor: S3 o SFTP, dónde está, la última subida buena y el último fallo | Sin conectar, probándose, conectado |
| Exportación | Un fichero cifrado con una copia entera, para descargarla | Haciéndose, lista. Caduca a las 24 horas |

Cada copia dice de dónde viene:

| Origen | Cuándo | Cuánto se guarda |
|---|---|---|
| Diaria | A las 3:00 | Según `OPS-R002` |
| A mano | Cuando la pide el `admin` | Según `OPS-R002`, como las diarias |
| Previa | Justo antes de restaurar | 14 días, fuera de la rotación: es para deshacer |
| Importada | Al subir un fichero exportado | 2 días: está para restaurarla |
| Traída | Al traerla del destino | 2 días: está para restaurarla. No se vuelve a subir |

## Quién puede hacer qué

Todo, solo el `admin`. Un `owner` o un `user` no ven la pantalla y la API les responde
`permission_denied`.

## Reglas de negocio

| ID | Regla |
|---|---|
| `OPS-R001` | Cada día, a la hora de `BACKUP_HOUR` (las 3:00 si no se dice), se hace una copia. Si a esa hora el servidor estaba apagado, se hace al arrancar. |
| `OPS-R002` | De las diarias y las hechas a mano se guardan todas las de los 7 días más recientes que tienen copia. De los días anteriores, solo una: la última del más antiguo de los 14 últimos días, contando hoy. Al rotar se borran las demás, y los ficheros que ya no usa ninguna copia. |
| `OPS-R003` | Una copia solo aparece cuando está entera: su base de datos se ha comprobado y cada fichero está copiado y comprobado por su contenido. Una que se corta a medias no aparece, y lo que dejó se limpia. |
| `OPS-R004` | Antes de escribir nada se comprueba el espacio: lo que falta por copiar, más 2 GB de margen. Si no cabe, no se escribe nada y se dice. |
| `OPS-R005` | Todo lo que sale del servidor va cifrado con `BACKUP_ENCRYPTION_KEY`, también los nombres. Sin esa clave no se sube ni se exporta nada. |
| `OPS-R006` | Al destino se sube copiando lo nuevo, nunca igualando las carpetas. En el destino solo se borra lo que la rotación ha quitado en el servidor, por su nombre exacto, y nunca un fichero que usa una copia que solo está allí. |
| `OPS-R007` | El destino es S3 o SFTP, uno cada vez, y el `admin` lo configura en el panel. Sus datos de acceso se guardan en un fichero propio del servidor. No van en la base de datos, ni en las copias, ni en los registros, y ninguna respuesta los devuelve. Un destino SFTP exige la huella del servidor. |
| `OPS-R008` | Restaurar pide la contraseña del `admin` y escribir la fecha y la hora de la copia. Antes se hace una copia previa de lo que hay. |
| `OPS-R009` | Restaurar comprueba la copia antes de tocar nada. Mientras dura, la web está en mantenimiento. Al acabar, la base de datos se pone al día y todas las sesiones se cierran. |
| `OPS-R010` | Se hace un encargo cada vez. Los demás esperan, en el orden en que se pidieron. |
| `OPS-R011` | Los encargos, el estado del destino y la lista de copias viven junto a las copias, fuera de la base de datos principal. |
| `OPS-R012` | Sin internet o sin destino, la copia diaria se hace igual. Una copia diaria o una subida que falla se reintenta a la hora. De un fallo se guarda un motivo de una lista cerrada, nunca el texto del error. |
| `OPS-R013` | Se guarda solo la última exportación, y se borra a las 24 horas. |
| `OPS-R014` | Exportar, importar, traer del destino, conectar, cambiar o desconectar el destino y restaurar quedan en `audit_log` (`DATA-R009`). |
| `OPS-R015` | Un destino nuevo se prueba antes de sustituir al que había: escribir, leer y borrar en su carpeta. Si falla, el que había sigue igual. |

Aclaraciones:

- **`OPS-R001`.** «Al arrancar» quiere decir: si ya ha pasado la hora y hoy no hay copia diaria. Con el
  equipo apagado varios días se hace una sola.
- **`OPS-R002`.** Con una copia cada día, la antigua es siempre de hace entre 8 y 14 días, contando hoy:
  cuando se sale de los 14, la sustituye la que acaba de salir de la semana. Así hay siempre algo de hace
  casi dos semanas, y nada más viejo. Un cliente borrado desaparece de las copias en 14 días como mucho
  (`DATA-R014`, ADR-0013). Los 7 días cuentan solo si tienen copia: con el servidor apagado varias
  semanas no se pierden todas al volver. De esos 7 días se guardan también las hechas a mano: una copia a
  mano no debe borrar la diaria de ese día, que es la buena si algo se estropeó antes de hacerla. Es una
  excepción a `DATA-R005`.
- **`OPS-R003`.** Algunos ficheros se sustituyen en la misma ruta, como la versión en PDF de un
  documento. Por eso la copia guarda cada fichero por su contenido, y su lista dice qué contenido había
  en cada ruta.
- **`OPS-R004`.** Los 2 GB son el mismo margen que deja la subida de documentos: una copia no puede
  dejar a la aplicación sin sitio.
- **`OPS-R005`.** Con la clave y rclone, una copia se abre en cualquier ordenador, sin la aplicación. Sin
  ella, no se abre en ninguno.
- **`OPS-R006`.** Igualar las carpetas borraría el destino entero si un día la del servidor apareciera
  vacía. Una copia que está en el destino y no en el servidor, como aquella de la que se trajo una o las
  de antes de perder el disco, la aplicación no la borra nunca: borrar allí un fichero suyo la
  rompería. Algunos servicios guardan las versiones anteriores de lo borrado, o instantáneas: entonces lo
  que rota sigue allí, cifrado. El manual dice cómo evitarlo en Backblaze B2 y en una Storage Box
  (ADR-0025).
- **`OPS-R007`.** La aplicación prepara la configuración de rclone con una lista cerrada de datos:
  nunca se pega una, porque con algunas opciones rclone ejecuta programas en el servidor. Sin la huella,
  otro servidor podría hacerse pasar por el de SFTP y quedarse con la contraseña. Basta una de las
  claves del servidor: se le pide que se identifique con una de las pegadas. Para cambiar un dato, se
  escriben todos otra vez: la web no los recibe de vuelta.
- **`OPS-R008`.** La fecha se escribe a mano: es la que se ve en la lista, y obliga a mirar cuál se ha
  elegido. Los intentos con una contraseña equivocada cuentan como los de entrar (`SEC-R004`).
- **`OPS-R009`.** Restaurar sustituye los datos de todos los talleres. Las sesiones guardadas en la copia
  volverían a valer, también las de alguien a quien se quitó el acceso después: por eso se cierran todas.
- **`OPS-R011`.** Restaurar sustituye la base de datos. Si los encargos estuvieran en ella, se perdería el
  propio encargo de restaurar, y la lista de copias volvería a la del día de la copia.
- **`OPS-R012`.** El texto de un error de rclone puede llevar parte de los datos de acceso. Reintentar a
  la hora, y no cada minuto, es para que un disco lleno no llene también los registros.
- **`OPS-R014`.** El `audit_log` está en la base de datos. La restauración se apunta en la ya restaurada,
  al terminar, para que no se pierda.
- **`OPS-R015`.** Así, unos datos mal escritos no dejan la instalación sin destino. Cambiar de destino no
  mueve nada: el nuevo empieza vacío y la siguiente subida le manda todas las copias del servidor. Lo
  que tenía el anterior se queda allí, y la aplicación deja de verlo.

## Restaurar, paso a paso

1. La web comprueba la contraseña y la fecha escrita, y deja el encargo.
2. `copias` comprueba la copia: que su base de datos está sana, que no es de una versión más nueva de la
   aplicación y que tiene todos sus ficheros. Si algo falla, termina sin tocar nada.
3. Pone la web en mantenimiento. La API responde `service_unavailable` a todo salvo a la salud, y el
   worker deja de tomar trabajos. Va antes de la copia previa: así nadie cambia nada después de hacerla.
4. Hace la copia previa.
5. Devuelve al almacén los ficheros que faltan. Solo añade: hasta aquí, nada ha cambiado para nadie.
6. Sustituye la base de datos de una vez, con la copia de SQLite.
7. La pone al día con las migraciones y cierra todas las sesiones.
8. Devuelve los ficheros que cambiaron sin cambiar de ruta, como la versión en PDF de un Word que se
   rehízo, y quita los que la base restaurada ya no usa. Todos siguen en la copia previa.
9. Apunta la restauración en `audit_log` y quita el mantenimiento.

Si algo falla antes del paso 6, se quita lo añadido; si falla después, como una migración que no se
puede hacer, se vuelve a la copia previa. En los dos casos se quita el mantenimiento y el encargo falla.
Si tampoco se puede volver a la copia previa, el mantenimiento se queda: mejor parada que con los datos
mezclados.

Un corte de luz a mitad deja los datos de antes o los de la copia, nunca una mezcla. El encargo apunta su
copia previa en cuanto la tiene, y que va a sustituir la base justo antes de hacerlo. Quitar el
mantenimiento es siempre lo último. Al volver a arrancar, `copias` mira la restauración que estaba en
curso antes de rotar, porque la copia que restauraba puede ser de las que sobran:

- Si ya no hay mantenimiento, había terminado, bien o deshecha. No repite nada, porque la web pudo
  cambiar algo ya, y el encargo queda como cortado.
- Si no había llegado al paso 6, quita lo añadido y el mantenimiento. El encargo queda como cortado.
- Si había llegado, sustituye la base otra vez y termina. Hacerlo dos veces da lo mismo: con el
  mantenimiento puesto, nadie ha cambiado nada. Si no puede terminar, vuelve a la copia previa.

Mientras haya mantenimiento, `migrate` no toca la base, que puede estar a medio restaurar: la pone al
día `copias`. Si el mantenimiento sigue puesto sin ninguna restauración en curso, es que no se pudo
volver a la copia previa: `copias` lo registra y lo quita quien administra.

## Invariantes

- En la lista nunca hay una copia a medias.
- Todo fichero que usa una copia está guardado junto a las copias.
- En el destino nunca hay nada sin cifrar.
- La clave y los datos de acceso del destino nunca están en la base de datos, las copias, los registros ni
  las respuestas.
- Nunca hay dos encargos en curso.
- Ninguna copia mantiene una transacción abierta mientras copia ficheros (`PERS-R002`).

## Casos particulares

- **Llega un encargo mientras se hace otro.** Espera (`OPS-R010`). El panel lo dice.
- **El destino lleno, o sin internet.** La copia del servidor sigue. La subida falla con su motivo y se
  reintenta a la hora.
- **El destino deja de aceptar los datos de acceso**, porque se retiró la clave en el servicio o se
  cambió la contraseña. El panel pide conectar otra vez.
- **Cambia la huella del servidor SFTP.** No se envía nada, tampoco la contraseña, y el panel lo dice.
  Puede que el servidor se haya reinstalado, o que otro se haga pasar por él: conectar otra vez, con la
  huella nueva, lo decide quien administra.
- **Se cambia de destino** (`OPS-R015`). Si el nuevo no vale, sigue el anterior.
- **Cambia la clave en `.env`.** Lo subido y exportado antes no se abre con la nueva. El panel lo avisa
  al notar el cambio, y la siguiente subida empieza de cero.
- **Un fichero exportado con otra clave.** Se rechaza al importarlo, sin escribir nada.
- **Una copia de una versión más nueva de la aplicación.** No se restaura: primero hay que actualizar.
- **Una copia de una versión anterior.** Se restaura y se pone al día (`OPS-R009`).
- **El disco de las copias no está montado.** La copia falla con su motivo y la aplicación sigue.

## Validaciones

| Campo | Regla | Error |
|---|---|---|
| Contraseña al restaurar | La del `admin` que lo pide | `validation_error`, en `body.password` |
| Fecha escrita al restaurar | La de la copia, tal cual se ve | `validation_error`, en `body.confirmation` |
| Datos del destino | Los de su tipo, en [`ops_contracts.md`](ops_contracts.md#put-apiv1backup-destination) | `validation_error`, en el campo de `body` |
| Fichero importado | Una exportación de Open Garage, cifrada con la clave de este servidor | `validation_error`, en `body.file` |

## Errores esperados

| Código | Cuándo | Qué ve el usuario |
|---|---|---|
| `permission_denied` | Quien lo pide no es `admin` | «No tienes permiso para esta operación» |
| `validation_error` | Ver «Validaciones» | El motivo, junto al campo |
| `not_found` | La copia o la exportación ya no existe | «Esa copia ya no está» |
| `conflict` | Restaurar con otro encargo en curso, subir sin destino, o guardar un destino mientras se prueba otro | Qué hay que esperar o hacer antes |
| `storage_full` | No hay sitio para la copia, la exportación o el fichero importado | Cuánto falta |
| `service_unavailable` | Cualquier petición mientras se restaura | «Se está restaurando una copia. Vuelve a intentarlo en unos minutos» |
| `too_many_attempts` | Demasiadas contraseñas equivocadas | Cuándo se puede volver a intentar |

Motivos por los que falla un encargo, en [`ops_contracts.md`](ops_contracts.md).

## Dependencias

- `identity`: comprobar la contraseña, cerrar todas las sesiones y el límite de intentos.
- `platform`: las migraciones, el `audit_log` y la copia previa a migrar, que se mantiene.
- `jobs`: el worker deja de tomar trabajos durante el mantenimiento.
- `container.py` une los casos de uso de `ops` con la API y con el servicio `copias` (`ARCH-R002`).
- rclone, solo en la imagen de `copias`, detrás de un puerto (`ARCH-R003`).

## Preguntas abiertas

- Ninguna.
