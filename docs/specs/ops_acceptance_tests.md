# Criterios de aceptación — `ops` (copias de seguridad)

> Fuente de verdad de los tests (`TEST-R002`). Se escriben antes del código y no se
> modifican para que pasen (`TEST-R001`).

Salvo que se diga otra cosa:

- El reloj es simulado: ninguna prueba espera de verdad a las 3:00.
- El destino se prueba con un servidor S3 y otro SFTP de prueba en el propio equipo, con el mismo
  `crypt` que en uno de verdad. Ninguna prueba sale a internet. Lo que solo pasa con un servicio de
  verdad (lleno, o con la clave retirada) se prueba con un `RemoteMirror` falso que pasa la misma suite
  de contrato (`TEST-R005`).
- Las bases de datos y las carpetas son temporales y reales (`TEST-R004`). Los datos son inventados.

## Camino feliz

### AC-001 — La copia diaria
- **Dado** una instalación con dos talleres, con documentos, coches y clientes
- **Cuando** llegan las 3:00
- **Entonces** aparece una copia `daily` con la base de datos, que pasa `integrity_check`, y con todos
  los ficheros de `STORAGE_ROOT`, cada uno comprobado por su `sha256`.
- **Y** mientras copiaba ficheros no había ninguna transacción abierta: una cuenta ha podido subir un
  documento.

### AC-002 — Un fichero se guarda una sola vez
- **Dado** una copia hecha ayer
- **Cuando** se hace la de hoy sin que haya cambiado ningún documento
- **Entonces** no se copia ningún fichero otra vez, y las dos copias se restauran enteras.

### AC-003 — Hacer una copia ahora
- **Dado** el `admin` en «Copias de seguridad»
- **Cuando** pulsa «Hacer una copia ahora»
- **Entonces** ve el encargo en marcha y, al terminar, la copia `manual` encabeza la lista, con su fecha
  y su tamaño.

### AC-004 — Restaurar
- **Dado** una copia de ayer, y hoy se ha borrado un cliente, se ha subido un documento y se ha
  enviado otro a la papelera
- **Cuando** el `admin` la restaura con su contraseña y la fecha de la copia
- **Entonces** el cliente vuelve, el documento subido hoy ya no está y el de la papelera vuelve a su
  sitio, en los dos talleres.
- **Y** el fichero del documento de hoy ya no está en `STORAGE_ROOT`, pero sí en la copia `before_restore`.
- **Y** todas las sesiones se han cerrado, también la del `admin`.
- **Y** la base restaurada tiene en `audit_log` un `backup.restored` con quién, cuándo y qué copia.

### AC-005 — Restaurar una copia de una versión anterior
- **Dado** una copia hecha antes de la última migración
- **Cuando** se restaura
- **Entonces** la base queda al día con las migraciones y la aplicación funciona.

### AC-006 — Exportar y descargar
- **Dado** una copia y la clave en `.env`
- **Cuando** el `admin` pulsa «Exportar» y, al terminar, «Descargar»
- **Entonces** recibe `open-garage-AAAA-MM-DD-HHMM.tar.bin`, y en `audit_log` quedan `backup.exported` y
  `backup.downloaded`.

### AC-007 — Una exportación se abre sin la aplicación
- **Dado** un fichero exportado
- **Cuando** se descifra con rclone y la clave, como cuenta el manual de administración
- **Entonces** sale un `tar` con `lista.json`, `base.db` y los ficheros de la copia.

### AC-008 — Importar y restaurar
- **Dado** un fichero exportado en otra instalación con la misma clave
- **Cuando** el `admin` lo importa
- **Entonces** aparece en la lista como copia `imported`, que caduca a los 2 días, y se puede restaurar
  como cualquier otra.
- **Y** en `audit_log` queda `backup.imported`.

### AC-009 — Conectar un destino
- **Dado** los datos de un *bucket* S3, y en otra prueba los de un servidor SFTP con su huella, y la
  clave en `.env`
- **Cuando** el `admin` los guarda en el panel
- **Entonces** `copias` escribe, lee y borra un fichero de prueba en
  `open-garage-exportaciones/<huella>/`, y el panel dice el tipo, el servidor y el *bucket* o la carpeta.
- **Y** los datos están en `./data/secretos/destino.json`, con permisos `0600`.
- **Y** en `audit_log` queda `backup.destination_connected`, con el tipo y el servidor.

### AC-010 — Subir al destino tras cada copia
- **Dado** un destino conectado
- **Cuando** termina la copia diaria
- **Entonces** se sube sola, cifrada, y la copia aparece en la lista como «también fuera».
- **Y** solo se suben los ficheros que no estaban ya.

### AC-011 — Traer una copia del destino
- **Dado** una copia que está en el destino y ya no en el servidor
- **Cuando** el `admin` pulsa «Traer al servidor»
- **Entonces** aparece como copia `from_drive`, con la fecha de cuando se trae y que caduca a los 2
  días, sin bajar los ficheros que ya había en el servidor.
- **Y** en `audit_log` queda `backup.fetched`, con el nombre que la copia tiene allí.
- **Y** no se vuelve a subir: sus datos ya están en el destino.

### AC-012 — Desconectar el destino
- **Dado** un destino conectado, con copias
- **Cuando** el `admin` lo desconecta
- **Entonces** sus datos de acceso se borran del servidor, las copias siguen en el destino y no se sube
  nada más.
- **Y** en `audit_log` queda `backup.destination_disconnected`.

### AC-013 — Cambiar de destino
- **Dado** un destino conectado, con copias
- **Cuando** el `admin` guarda otro cuyos datos el servicio no acepta
- **Entonces** el encargo `connect` falla con su motivo, los datos nuevos se borran y el destino de antes
  sigue conectado, igual que estaba.
- **Y** cuando guarda otro que sí vale, este sustituye al de antes, la siguiente subida le manda todas
  las copias del servidor y en el de antes no se borra nada.

### AC-014 — Ver lo que hay en el destino
- **Dado** un destino al que ya se subieron copias, con esta clave
- **Cuando** el `admin` lo conecta
- **Entonces** el panel enseña las copias que hay allí, sin esperar a subir nada. Una que se quedó a
  medias, sin su lista, no sale.
- **Y** tras cada subida la lista se pone al día, y cada copia del servidor que también está allí sale
  como «también fuera».

### AC-015 — Lo que usa una copia que solo está en el destino
- **Dado** una copia que está en el destino y ya no en el servidor
- **Cuando** en el servidor rota otra que usaba alguno de sus ficheros, y después se sube
- **Entonces** en el destino se borra la copia que rotó, pero no esos ficheros: la que solo está allí
  sigue entera.
- **Y** si la lista de la que solo está allí no se puede leer, esa vez no se borra allí ningún fichero.

## Casos límite

### AC-101 — Dos semanas de copias
- **Dado** una copia diaria cada día, desde el día 1
- **Cuando** rota tras la del día 14
- **Entonces** quedan la del día 1 y las de los días 8 al 14.
- **Y** tras la del día 15 quedan la del día 8 y las de los días 9 al 15.
- **Y** tras la del día 22 quedan la del día 15 y las de los días 16 al 22.

### AC-102 — Varias copias el mismo día
- **Dado** la copia diaria y dos hechas a mano el mismo día
- **Cuando** ese día sale de los 7 más recientes
- **Entonces** de ese día queda como mucho la última.

### AC-103 — El servidor estuvo apagado
- **Dado** el servidor apagado durante tres semanas, con copias de antes
- **Cuando** arranca después de las 3:00
- **Entonces** hace una sola copia diaria, y quedan esa y las 6 más recientes de antes: cuentan los días
  que tienen copia, no los del calendario.

### AC-104 — La rotación limpia los ficheros
- **Dado** un fichero que solo usaba la copia que la rotación borra
- **Cuando** rota
- **Entonces** el fichero se borra de las copias, y los que usan otras siguen.

### AC-105 — Lo que no rota
- **Dado** una copia `before_restore`, una `imported` y una `from_drive`
- **Cuando** rota
- **Entonces** no las toca. Se borran al cumplir 14, 2 y 2 días.

### AC-106 — Un fichero sustituido en la misma ruta
- **Dado** un documento Word cuya versión en PDF se rehace después de una copia
- **Cuando** se restaura esa copia
- **Entonces** vuelve la versión en PDF que había al hacerla.

### AC-107 — Un corte durante la copia
- **Dado** una copia que se corta a mitad
- **Cuando** `copias` vuelve a arrancar
- **Entonces** esa copia no aparece, `haciendose/` está vacía y el encargo ha fallado con `interrupted`.

### AC-108 — Un corte durante la restauración
- **Dado** una restauración que se corta antes de sustituir la base, y otra que se corta después
- **Cuando** `copias` vuelve a arrancar
- **Entonces** en la primera siguen los datos de antes y se quita el mantenimiento; en la segunda
  termina la restauración. En ninguna se mezclan los datos de antes con los de la copia.

### AC-109 — De uno en uno
- **Dado** una exportación en marcha
- **Cuando** el `admin` pide una copia y luego una subida al destino
- **Entonces** esperan, y se hacen en ese orden cuando termina la exportación.

### AC-110 — Solo la última exportación
- **Dado** una exportación lista
- **Cuando** se hace otra, o pasan 24 horas
- **Entonces** la anterior se borra del servidor.

### AC-111 — Cambia la clave
- **Dado** un destino conectado y una clave nueva en `.env`
- **Cuando** el `admin` abre el panel
- **Entonces** ve el aviso de que lo subido antes no se abre con la clave nueva, y no ve las copias de
  allí ni ninguna como «también fuera».
- **Y** la siguiente subida va a otra carpeta dentro de `open-garage-exportaciones`, y la anterior no se
  toca.

### AC-112 — En el destino solo se borra lo que rota
- **Dado** un destino con copias, y la carpeta de copias del servidor vacía porque el disco no se montó
- **Cuando** toca subir
- **Entonces** en el destino no se borra nada.
- **Y** cuando la rotación borra una copia, en el destino se borra esa misma.

### AC-113 — Un cliente borrado sale de las copias
- **Dado** un cliente borrado el día 1, con una copia diaria cada día
- **Cuando** rota tras la copia del día 15
- **Entonces** ninguna de las copias que quedan tiene sus datos (`DATA-R014`).

### AC-114 — Basta una de las claves del servidor SFTP
- **Dado** un servidor SFTP con claves de varios tipos, como ED25519 y ECDSA
- **Cuando** el `admin` lo conecta pegando solo una de ellas
- **Entonces** se conecta: rclone le pide que se identifique con una de las pegadas, y no con otra
  suya que daría por cambiada.
- **Y** si ninguna de las pegadas es de un tipo que el servidor tiene, no se le envía nada, tampoco la
  contraseña, y el encargo falla con `remote_host_changed`.

## Casos de error

### AC-201 — No cabe
- **Dado** menos espacio libre que lo que falta por copiar más 2 GB
- **Cuando** toca la copia
- **Entonces** no se escribe nada, el encargo falla con `storage_full` y el panel dice cuánto falta.
- **Y** la aplicación sigue funcionando.

### AC-202 — El disco de las copias no está
- **Dado** `BACKUP_TARGET_PATH` sin poder escribir en él
- **Cuando** toca la copia
- **Entonces** falla con `target_unavailable`, y la API y el worker siguen funcionando.

### AC-203 — Contraseña o fecha equivocadas
- **Dado** el `admin` restaurando una copia
- **Cuando** escribe mal su contraseña, o una fecha que no es la de la copia
- **Entonces** responde 422 en `body.password` o en `body.confirmation`, y no se deja ningún encargo.
- **Y** tras demasiados intentos responde 429, como al entrar.

### AC-204 — Restaurar con otro encargo pendiente
- **Dado** una subida al destino en marcha
- **Cuando** el `admin` pide restaurar
- **Entonces** responde 409 y dice que espere a que termine.

### AC-205 — Una copia dañada
- **Dado** una copia cuya base de datos no pasa `integrity_check`, u otra a la que le falta un fichero
- **Cuando** se pide restaurarla
- **Entonces** el encargo falla con `damaged`, no se hace la copia previa, no se entra en mantenimiento
  y no cambia nada.

### AC-206 — Una copia de una versión más nueva
- **Dado** una copia hecha con una versión más nueva de la aplicación
- **Cuando** se pide restaurarla
- **Entonces** falla con `newer_version` y no cambia nada.

### AC-207 — La base restaurada no se pone al día
- **Dado** una copia cuya migración falla
- **Cuando** se restaura
- **Entonces** vuelven los datos de la copia previa, se quita el mantenimiento y el encargo falla con
  `migration_failed`.

### AC-208 — Sin clave
- **Dado** `BACKUP_ENCRYPTION_KEY` vacía
- **Cuando** el `admin` pide exportar, importar, conectar un destino o subir
- **Entonces** responde 409 y dice que falta la clave en el servidor.
- **Y** la copia diaria del servidor se hace igual.

### AC-209 — Un fichero de otra clave, o que no es una exportación
- **Dado** un fichero exportado con otra clave, y otro cualquiera
- **Cuando** el `admin` los importa
- **Entonces** el que no empieza como un fichero de rclone responde 422 en `body.file` sin escribirse;
  el otro falla con `wrong_key` y se borra.

### AC-210 — Un fichero importado que no cabe
- **Dado** un fichero que, con su margen, no cabe
- **Cuando** el `admin` lo importa
- **Entonces** responde 507 antes de escribir nada en disco.

### AC-211 — Unos datos que no valen
- **Dado** una dirección S3 sin `https://`, un puerto fuera de rango, una carpeta con `..`, una huella
  que no sale de `ssh-keyscan` o un campo con un salto de línea
- **Cuando** el `admin` los guarda
- **Entonces** responde 422 en ese campo, sin repetir lo escrito, y no se guarda nada.
- **Y** con unos datos bien escritos que el servicio no acepta, el encargo `connect` falla con
  `remote_unauthorized`, o con `remote_not_found` si no está el *bucket*, y se borran del servidor.

### AC-212 — El destino deja de aceptar los datos de acceso
- **Dado** un destino conectado cuya clave se ha retirado en el servicio
- **Cuando** toca subir
- **Entonces** falla con `remote_unauthorized`, y el panel pide conectar otra vez.

### AC-213 — Sin internet
- **Dado** un destino conectado y sin salida a internet
- **Cuando** llegan las 3:00
- **Entonces** la copia del servidor se hace, la subida falla con `remote_unreachable` y se vuelve a
  intentar a la hora.

### AC-214 — Una copia o una exportación que ya no está
- **Dado** una copia borrada por la rotación
- **Cuando** se pide restaurarla o exportarla
- **Entonces** responde 404.

### AC-215 — Cambia la huella del servidor SFTP
- **Dado** un destino SFTP conectado
- **Cuando** el servidor responde con otra huella
- **Entonces** no se le envía nada, tampoco la contraseña, y el encargo falla con
  `remote_host_changed`.
- **Y** el panel lo dice, sin volver a conectar solo.

### AC-216 — Una copia que no llega entera
- **Dado** una copia del destino a la que le falta un fichero, o con la base de datos dañada
- **Cuando** el `admin` la trae
- **Entonces** el encargo falla con `damaged`, y en el servidor no aparece ninguna copia a medias.
- **Y** sin sitio para la copia entera, falla con `storage_full` antes de bajar nada.

## Seguridad

### AC-301 — Solo el administrador
- **Dado** un `owner` y un `user`
- **Cuando** piden cualquiera de las rutas de `ops`
- **Entonces** responden 403 `permission_denied`, y en su menú no está «Copias de seguridad».

### AC-302 — Los datos de acceso no salen de su fichero
- **Dado** un destino S3 conectado, y otro SFTP
- **Cuando** se mira la base de datos, `estado.db`, las copias, lo subido al destino, los registros del
  servidor, `audit_log` y todas las respuestas de la API, también las de error
- **Entonces** ni el secreto de S3 ni la contraseña de SFTP aparecen en ninguno. Tampoco la clave.

### AC-303 — Lo que no viaja en la copia
- **Dado** una copia
- **Cuando** se mira lo que lleva
- **Entonces** no lleva `.env`, `secretos/`, `estado.db`, los certificados ni las copias previas a migrar.

### AC-304 — En el destino no hay nada legible
- **Dado** una subida al destino
- **Cuando** se mira lo que hay en la carpeta, sin la clave
- **Entonces** ningún nombre de copia, de fichero ni de carpeta, ni ningún contenido, se lee.

### AC-305 — Ni contraseñas ni mensajes de rclone
- **Dado** una restauración con la contraseña equivocada, y una subida que falla
- **Cuando** se miran los registros, `estado.db` y las respuestas
- **Entonces** no está la contraseña, ni el texto de rclone: solo el motivo de la lista.

### AC-306 — Mantenimiento
- **Dado** una restauración en marcha
- **Cuando** cualquier cuenta usa la web o la API
- **Entonces** recibe 503 `service_unavailable` con `reason: restoring`, salvo `/health` y
  `/health/ready`, y la web enseña «Se está restaurando una copia. Vuelve a intentarlo en unos
  minutos».
- **Y** el worker no toma ningún trabajo.
- **Y** al terminar, la web vuelve sola a la pantalla de entrar.

## Degradación

### AC-311 — Sin IA
- **Dado** `LLM_ENABLED=false`
- **Cuando** se hacen copias, se exportan y se restauran
- **Entonces** todo funciona igual.

### AC-312 — Sin internet y sin destino
- **Dado** una instalación sin salida a internet y sin destino
- **Cuando** pasan los días
- **Entonces** se hacen las copias diarias, rotan, se exportan, se importan y se restauran.

## La pantalla

### AC-401 — Lo que se ve
- **Dado** el `admin` en «Copias de seguridad»
- **Cuando** la abre
- **Entonces** ve la última copia y la próxima, el espacio libre, si hay clave, el destino y el último
  fallo, con un texto también para un motivo que no conozca.

### AC-402 — La ventana de restaurar
- **Dado** el `admin` pulsando «Restaurar» en una copia
- **Cuando** se abre la ventana
- **Entonces** dice que se sustituyen los datos de todos los talleres, pide la contraseña y la fecha, y
  no deja pegar en el campo de la fecha.

### AC-403 — Encargos en marcha
- **Dado** un encargo en marcha
- **Cuando** el `admin` está en la pantalla
- **Entonces** lo ve avanzar sin recargar, y al terminar la lista se pone al día.

### AC-404 — Solo con el teclado y con un lector de pantalla
- **Dado** la pantalla y sus ventanas
- **Cuando** se usan solo con el teclado y con un lector de pantalla
- **Entonces** todo se puede hacer, el foco vuelve a su sitio al cerrar una ventana, y la revisión
  automática de accesibilidad no encuentra fallos.

### AC-405 — Exportar y descargar desde la pantalla
- **Dado** el `admin` en «Copias de seguridad», con la clave en `.env`
- **Cuando** pulsa «Exportar» en una copia
- **Entonces** ve el encargo avanzar y, al terminar, «Exportación» dice de qué copia es, cuánto ocupa y
  hasta cuándo se descarga, con «Descargar», que guarda el fichero.
- **Y** mientras haya una exportación pedida, no puede pedir otra. Sin clave, se le dice por qué no.

### AC-406 — Importar viendo cuánto lleva
- **Dado** el `admin` en «Importar una copia», con un fichero exportado
- **Cuando** lo elige
- **Entonces** ve cuánto lleva subido, puede cancelarlo hasta que ha salido entero y, al terminar, ve el
  encargo `import`. Al acabar este, la copia está en la lista como «Importada».
- **Y** sin clave, con otra importación esperando, si pasa de 64 GB, si no cabe con su margen o si no
  empieza como un fichero de rclone, se le dice antes de enviar nada.

### AC-407 — Conectar un destino desde la pantalla
- **Dado** el `admin` en «Copias de seguridad», sin destino
- **Cuando** elige S3 o SFTP, escribe sus datos y los guarda
- **Entonces** ve el encargo `connect` avanzar y, al terminar, dónde está el destino, o el motivo si no
  vale.
- **Y** la clave, el secreto y la contraseña no se rellenan solos, ni al volver a abrir el formulario
  con «Cambiar».
- **Y** mientras se prueba, no puede enviar otro.

### AC-408 — Subir, traer y desconectar desde la pantalla
- **Dado** el `admin` en «Copias de seguridad», con un destino conectado y copias allí
- **Cuando** pulsa «Traer al servidor» en una, o «Subir ahora»
- **Entonces** ve el encargo avanzar y, al terminar, la copia está en la lista como «Traída del
  destino», o «Última subida» dice la hora. Mientras está pedido, no lo puede pedir otra vez.
- **Y** «Desconectar» pregunta antes. Al confirmarlo, la pantalla deja de enseñar el destino y sus
  copias, y ninguna de la lista sale como «también fuera».

## Trazabilidad

| Regla | Criterios |
|---|---|
| `OPS-R001` | AC-001, AC-103 |
| `OPS-R002` | AC-101, AC-102, AC-103, AC-104, AC-105, AC-113 |
| `OPS-R003` | AC-001, AC-002, AC-106, AC-107, AC-216 |
| `OPS-R004` | AC-201, AC-210, AC-216, AC-406 |
| `OPS-R005` | AC-007, AC-208, AC-209, AC-304, AC-405, AC-406 |
| `OPS-R006` | AC-010, AC-011, AC-013, AC-015, AC-111, AC-112, AC-408 |
| `OPS-R007` | AC-009, AC-114, AC-211, AC-215, AC-302, AC-407, AC-408 |
| `OPS-R008` | AC-004, AC-203, AC-402 |
| `OPS-R009` | AC-004, AC-005, AC-108, AC-205, AC-206, AC-207, AC-306 |
| `OPS-R010` | AC-109, AC-204, AC-408 |
| `OPS-R011` | AC-004, AC-014, AC-303 |
| `OPS-R012` | AC-212, AC-213, AC-305, AC-312 |
| `OPS-R013` | AC-110, AC-405 |
| `OPS-R014` | AC-004, AC-006, AC-008, AC-009, AC-011, AC-012 |
| `OPS-R015` | AC-009, AC-013, AC-211 |
| `WKS-R005` | AC-301 |
| `WEB-R009` | AC-408 |
| `SEC-R001` | AC-305 |
| `SEC-R004` | AC-203 |
| `SEC-R015` | AC-302, AC-407 |
| `DATA-R014` | AC-113 |
| `API-R005` | AC-209, AC-210 |
| `PERS-R002` | AC-001 |
| `ARCH-R004` | AC-306 |
