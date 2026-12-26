# Criterios de aceptación — `documents`

> Fuente de verdad de los tests (`TEST-R002`). Se escriben antes del código y no se
> modifican para que pasen (`TEST-R001`).

Salvo que se diga otra cosa, quien actúa es un `user`. Los documentos son inventados y se generan
en la propia prueba (`TEST-R006`). Lo que ocurre al borrar una categoría, un modelo o un coche se
prueba en [`taxonomy_acceptance_tests.md`](taxonomy_acceptance_tests.md) y
[`vehicles_acceptance_tests.md`](vehicles_acceptance_tests.md).

## Camino feliz

### AC-001 — Subir un documento
- **Dado** una cuenta de cualquier rol
- **Cuando** sube un PDF con título, tipo y categoría, para todos los coches
- **Entonces** responde 201, privado, general, sin descripción y sin vínculos.
- **Y** aparece el primero en la lista de su taller, y el fichero está en el disco.

### AC-002 — Documento completo
- **Dado** dos modelos y dos coches del taller
- **Cuando** se sube un documento con una descripción de varias líneas y vinculado a los cuatro
- **Entonces** al consultarlo se reciben la descripción con sus saltos de línea y los cuatro
  vínculos.

### AC-003 — Todos los formatos
- **Dado** un PDF, un JPG, un PNG, un WebP, un TXT, un `.docx` y un `.xlsx`
- **Cuando** se suben
- **Entonces** los siete responden 201 con su formato.
- **Y** al descargarlos se reciben los mismos bytes.

### AC-004 — Descargar nada más subirlo
- **Dado** un documento recién subido, sin worker en marcha
- **Cuando** se pide su fichero
- **Entonces** responde 200, con el tipo de su formato y un nombre que sale del título.
- **Y** Word y Excel, y cualquiera con `?download=true`, llegan como descarga. Los demás, para
  verlos.

### AC-005 — Pedir una parte
- **Dado** un PDF
- **Cuando** se pide con `Range` un trozo del medio
- **Entonces** responde 206 con ese trozo.

### AC-006 — Corregir un documento
- **Dado** un documento con descripción y modelos
- **Cuando** se cambian el título, el tipo y la categoría, se vacía la descripción y se envía otra
  lista de modelos
- **Entonces** cambia todo eso, y conserva el fichero, los coches y la fecha.

### AC-007 — Vincular y desvincular un coche
- **Dado** un documento y un coche del taller
- **Cuando** se vincula, y después se desvincula
- **Entonces** las dos veces responde 204, y el coche aparece y desaparece de `vehicle_ids`.

### AC-008 — Compartir
- **Dado** un documento privado, vinculado a un coche
- **Cuando** el `owner` lo comparte
- **Entonces** responde 204, y otro taller lo ve en su lista, lo consulta y lo descarga.
- **Y** el otro taller no ve a qué coche está vinculado, el nombre original del fichero ni de quién
  es.

### AC-009 — Dejar de compartir y volver a compartir
- **Dado** un documento compartido que otro taller ha anotado y vinculado a un coche suyo
- **Cuando** el `owner` deja de compartirlo
- **Entonces** el otro taller recibe 404 en el documento, el fichero y las anotaciones, y no sale en
  ninguna lista suya.
- **Y** si se vuelve a compartir, el otro taller recupera sus anotaciones y su vínculo.

### AC-010 — Papelera
- **Dado** un documento con modelos, coches y anotaciones
- **Cuando** se envía a la papelera
- **Entonces** deja de salir en la lista y sale en la de la papelera, solo para su taller.
- **Y** al recuperarlo conserva todo lo que tenía.

### AC-011 — Eliminar para siempre
- **Dado** un documento en la papelera
- **Cuando** lo elimina el `owner`, o el `admin` en su propio taller
- **Entonces** responde 204, al consultarlo responde 404 y su fichero ya no está en el disco.

### AC-012 — Anotaciones
- **Dado** un documento
- **Cuando** dos cuentas del taller escriben anotaciones, unas con página y otras sin ella
- **Entonces** las dos ven todas, con quién las escribió: primero las que no tienen página y después
  por página.

### AC-013 — Modificar y borrar una anotación
- **Dado** una anotación propia
- **Cuando** se cambia el texto y se vacía la página, y después se borra
- **Entonces** muestra cuándo se modificó, conserva la fecha en que se escribió, y al borrarla deja
  de salir.

### AC-014 — El responsable borra una anotación ajena
- **Dado** una anotación de un `user`
- **Cuando** la borra el `owner`
- **Entonces** responde 204.

### AC-015 — Anotar un documento compartido
- **Dado** un documento compartido por otro taller
- **Cuando** los dos talleres escriben anotaciones
- **Entonces** cada uno ve solo las suyas.

### AC-016 — Tamaño máximo
- **Dado** un máximo de 200 MB
- **Cuando** el `admin` lo baja a 1 MB
- **Entonces** todos los talleres reciben 413 con un fichero mayor, y los que ya estaban se siguen
  descargando.

### AC-017 — El admin corrige un documento compartido
- **Dado** un documento compartido por otro taller
- **Cuando** el `admin` cambia su título, su categoría y sus modelos
- **Entonces** responde 200 y lo ven todos.

### AC-018 — Para una marca
- **Dado** una marca con modelos
- **Cuando** se sube un documento solo para esa marca, escrita en minúsculas y sin tildes
- **Entonces** responde 201, no general, con la marca como sale en la lista.
- **Y** al corregirlo como general sin quitarla responde 422 en `body.is_general`, y quitándola queda
  general.

## Casos límite

### AC-101 — Mismo fichero en el taller
- **Dado** un documento del taller
- **Cuando** se sube el mismo fichero con otro nombre y otro título
- **Entonces** responde 409 con el identificador del que ya existe, y no se guarda nada.
- **Y** si está en la papelera, el aviso lo dice.

### AC-102 — Mismo fichero compartido por otro taller
- **Dado** un documento compartido por otro taller
- **Cuando** se sube el mismo fichero
- **Entonces** responde 409 con el identificador del compartido.

### AC-103 — Mismo fichero, privado de otro taller
- **Dado** un documento privado de otro taller
- **Cuando** se sube el mismo fichero
- **Entonces** responde 201, exactamente igual que si nadie lo tuviera.
- **Y** en el disco hay un solo fichero.
- **Y** si uno de los dos talleres elimina el suyo, el otro lo sigue descargando. Cuando lo elimina
  también el segundo, desaparece del disco.

### AC-104 — Compartir algo ya compartido
- **Dado** dos talleres con el mismo fichero, y uno lo ha compartido
- **Cuando** el otro comparte el suyo
- **Entonces** responde 409 con el identificador del que ya está compartido.

### AC-105 — Dos subidas a la vez del mismo fichero
- **Dado** dos peticiones simultáneas del mismo taller con el mismo fichero
- **Cuando** se atienden
- **Entonces** una responde 201 y la otra, 409, y en el disco queda un solo fichero.

### AC-106 — Eliminar mientras otro taller sube lo mismo
- **Dado** un documento en la papelera de un taller
- **Cuando** se elimina a la vez que otro taller sube el mismo fichero
- **Entonces** el documento nuevo se descarga bien, sea cual sea el orden.

### AC-107 — Filtrar por categoría
- **Dado** documentos en «Motor», en una subcategoría suya y en otra categoría
- **Cuando** se filtra por «Motor»
- **Entonces** salen los dos primeros.

### AC-108 — Combinar filtros
- **Dado** documentos de varios tipos, modelos y coches, propios y compartidos
- **Cuando** se combinan los filtros
- **Entonces** salen solo los que cumplen todos.

### AC-109 — Lista por páginas
- **Dado** varios documentos subidos en el mismo instante
- **Cuando** se piden en páginas seguidas
- **Entonces** al juntarlas salen todos, sin repetir ninguno.

### AC-110 — Repetir una acción ya hecha
- **Dado** un documento
- **Cuando** se comparte, se vincula o se envía a la papelera dos veces
- **Entonces** la segunda responde igual que la primera, y no se anota otra vez.

### AC-111 — La extensión no cuenta
- **Dado** un PDF llamado `foto.jpg`
- **Cuando** se sube
- **Entonces** se guarda como PDF.

### AC-112 — Texto antiguo
- **Dado** un `.txt` con tildes en UTF-8 y otro con la codificación antigua de Windows
- **Cuando** se descargan
- **Entonces** los dos indican su codificación, y las tildes se leen bien.

### AC-113 — Foto con ubicación
- **Dado** una foto girada y con la ubicación dentro
- **Cuando** se comparte y la descarga otro taller
- **Entonces** recibe la misma imagen, con el mismo giro y sin la ubicación.
- **Y** el taller que la subió sigue descargando la original.

### AC-114 — Nombre de fichero peligroso
- **Dado** un fichero llamado `../../etc/passwd`, uno con barras de Windows y otro larguísimo
- **Cuando** se suben
- **Entonces** se guardan dentro del almacén, con un nombre que no contiene nada del original.

### AC-115 — Título con signos
- **Dado** un documento titulado `Frenos 1/2: "señal" ñ`
- **Cuando** se descarga
- **Entonces** el navegador recibe un nombre válido, con sus letras y sin signos prohibidos.

### AC-116 — Valores repetidos
- **Dado** un modelo
- **Cuando** se envía dos veces en la misma lista
- **Entonces** se vincula una vez.

### AC-117 — Subida grande a través de la web
- **Dado** la aplicación completa en Docker
- **Cuando** se sube un documento de 150 MB
- **Entonces** responde 201, y la memoria de la API no crece en proporción al fichero.
- **Y** las demás rutas siguen rechazando más de 1 MB.

### AC-118 — Máximo de fábrica
- **Dado** una instalación en la que nadie ha cambiado el máximo
- **Cuando** se consulta
- **Entonces** es `MAX_UPLOAD_MB`.

### AC-119 — Cuántos hay en cada categoría
- **Dado** documentos en una categoría y en sus subcategorías, propios, compartidos por otro taller y
  uno en la papelera
- **Cuando** se pide la cuenta por categorías
- **Entonces** cada una suma los suyos y los de sus subcategorías, sin la papelera, y coincide con el
  total de la lista con ese filtro.
- **Y** lo mismo con `own=true` y con `shared=true`.
- **Y** una categoría sin documentos no aparece.

### AC-120 — Los documentos que ya había
- **Dado**, antes de la migración, un documento sin vínculos, otro con solo un coche de su taller,
  otro con un modelo, y uno compartido sin vínculos de su taller pero vinculado a un coche de otro
- **Cuando** se migra
- **Entonces** el primero y el último quedan generales, y los otros dos no.

### AC-121 — Corregirlo hasta dejarlo sin nada
- **Dado** un documento general
- **Cuando** se corrige con `is_general` falso, sin marcas ni modelos
- **Entonces** responde 200, y no es general ni tiene vínculos.

## Casos de error

### AC-201 — Rol insuficiente
- **Dado** una cuenta `user`
- **Cuando** intenta compartir, dejar de compartir, eliminar para siempre o cambiar el tamaño máximo
- **Entonces** responde 403 y no cambia nada. El tamaño máximo tampoco lo cambia un `owner`.

### AC-202 — Aislamiento entre talleres
- **Dado** dos talleres con documentos privados, papeleras y anotaciones
- **Cuando** uno lista, consulta, descarga, corrige, comparte, vincula, anota o elimina
- **Entonces** no alcanza nada del otro: responde 404, igual que con algo que no existe, y nada
  cambia.
- **Y** tampoco lo alcanza el `admin` desde el suyo.

### AC-203 — El taller no se elige
- **Dado** una sesión
- **Cuando** envía `workshop_id` al subir o corregir un documento, o al anotarlo
- **Entonces** responde 422 y no cambia nada.

### AC-204 — Tocar lo que comparte otro
- **Dado** un documento compartido por otro taller
- **Cuando** un `owner` intenta corregirlo, enviarlo a la papelera, eliminarlo o dejar de
  compartirlo
- **Entonces** responde 403 y no cambia nada.
- **Y** el `admin` recibe 403 en todo menos en corregir sus datos.

### AC-205 — Coche de otro taller
- **Dado** un coche de otro taller
- **Cuando** se indica al subir un documento o al vincularlo
- **Entonces** responde igual que con un coche que no existe: 422 al subir y 404 al vincular.
- **Y** la base de datos rechaza la unión aunque se intente sin pasar por la aplicación.

### AC-206 — Formato no admitido
- **Dado** un ejecutable llamado `manual.pdf`, una página web, un SVG, un ZIP, un `.doc`, un fichero
  vacío, y un Word y un Excel con macros, también con la extensión cambiada
- **Cuando** se suben
- **Entonces** responden 422, nombran `body.file` y no se guarda nada.

### AC-207 — Datos no válidos
- **Dado** un documento nuevo o uno que se corrige
- **Cuando** falta el título, la categoría o el tipo, un dato es demasiado largo, el tipo no existe,
  hay más de 20 marcas o de 50 modelos, o no existe la categoría, una marca o un modelo
- **Entonces** responde 422, nombra el campo, no repite lo escrito, no cambia nada y no queda ningún
  fichero en el disco.

### AC-208 — Demasiado grande
- **Dado** un fichero mayor que el máximo
- **Cuando** se sube
- **Entonces** responde 413 con el máximo vigente, antes de recibirlo entero.

### AC-209 — Sin sesión
- **Dado** nadie ha entrado
- **Cuando** se empieza a subir un documento grande
- **Entonces** responde 401 sin esperar a recibirlo.

### AC-210 — Sin espacio
- **Dado** un disco al que le quedarían menos de 2 GB
- **Cuando** se sube un documento
- **Entonces** responde 507 y no se guarda nada. Lo demás sigue funcionando.

### AC-211 — Pasos en orden
- **Dado** un documento compartido, otro privado y otro en la papelera
- **Cuando** se intenta borrar el primero, eliminar el segundo y compartir el tercero
- **Entonces** los tres responden 409 y no cambia nada.

### AC-212 — Anotación ajena
- **Dado** una anotación de otra persona del taller
- **Cuando** la modifica cualquiera, o la borra un `user`
- **Entonces** responde 403 y no cambia nada.

### AC-213 — Anotación no válida
- **Dado** un documento
- **Cuando** se anota sin texto, con un texto demasiado largo o con la página 0
- **Entonces** responde 422 y nombra el campo.

### AC-214 — Fallo al guardar
- **Dado** un fallo de la base de datos al subir, o al eliminar para siempre
- **Cuando** se produce
- **Entonces** responde 500. Al subir, no queda ningún fichero. Al eliminar, el documento sigue
  entero y se descarga.

### AC-215 — Qué se anota
- **Dado** un documento que se sube, se corrige, se comparte, se retira, se borra y se elimina
- **Cuando** se consulta `audit_log`
- **Entonces** están compartir, retirar y eliminar, con quién, cuál, cuándo y en qué taller.
- **Y** también que el `admin` corrige el de otro taller o cambia el tamaño máximo.

### AC-216 — Nada privado en los registros
- **Dado** un documento con título, descripción, nombre de fichero y anotaciones
- **Cuando** se usa, se rechaza un dato y falla la base de datos
- **Entonces** nada de eso aparece en los registros ni en `audit_log`.

### AC-217 — Nada de lo subido se ejecuta
- **Dado** un `.txt` que contiene una página web con código
- **Cuando** se abre
- **Entonces** llega como texto, con las cabeceras que impiden ejecutarlo.

### AC-219 — Sin decir para qué coches sirve
- **Cuando** se sube un documento que no es general ni tiene marcas, modelos o coches, u otro general
  y con una marca
- **Entonces** responde 422 en `body.is_general`, no cambia nada y no queda ningún fichero en el
  disco.

## Degradación

### AC-218 — La cuenta no revela lo ajeno
- **Dado** una categoría en la que solo hay documentos privados de otro taller
- **Cuando** se pide la cuenta por categorías, también como `admin`
- **Entonces** esa categoría no aparece.

### AC-301 — Sin IA y sin internet
- **Dado** `LLM_ENABLED=false` y sin salida a internet
- **Cuando** se usa el módulo
- **Entonces** todo funciona con normalidad.

### AC-302 — Falta un fichero del disco
- **Dado** un documento cuyo fichero ha desaparecido
- **Cuando** se descarga
- **Entonces** responde 500 con el identificador de la petición, y queda registrado. Los datos del
  documento se siguen consultando.

## Cómo se comprueba cada uno

| Criterios | Dónde |
|---|---|
| Validaciones, estados y permisos sobre un documento | `backend/tests/unit/`, sin base de datos (`TEST-R003`) |
| AC-001 a AC-302, salvo AC-117 | `backend/tests/integration/`, con SQLite y disco reales |
| AC-202, AC-203 y AC-205 | Además, prueba de aislamiento de los repositorios con dos talleres (`TEST-R010`) |
| AC-117 | `scripts/`, con la aplicación completa en Docker |

## Trazabilidad

| Regla | Criterios |
|---|---|
| `DOC-R001` | AC-001, AC-207 |
| `DOC-R002` | AC-001, AC-002, AC-006, AC-007, AC-018, AC-116, AC-120, AC-121, AC-207, AC-219 |
| `DOC-R003` | AC-101, AC-102, AC-105 |
| `DOC-R004` | AC-004, AC-005, AC-302 |
| `DOC-R005` | AC-001, AC-008 |
| `DOC-R006` | AC-012, AC-015, AC-202. El índice, en E8 |
| `DOC-R007` | Se completa en `sources` |
| `DOC-R008` | AC-101 a AC-106 |
| `DOC-R009` | AC-016, AC-117, AC-118, AC-201, AC-208 |
| `DOC-R010` | AC-008, AC-009, AC-201, AC-204 |
| `DOC-R011` | AC-017, AC-204 |
| `DOC-R012` | AC-010, AC-011, AC-201, AC-211 |
| `DOC-R013` | En `vehicles_acceptance_tests.md` |
| `DOC-R014` | AC-003, AC-111, AC-112, AC-206 |
| `DOC-R015` | AC-012 a AC-014, AC-212, AC-213 |
| `DOC-R016` | AC-113 |
| `WKS-R001` a `WKS-R006` | AC-008, AC-009, AC-103, AC-119, AC-202 a AC-205, AC-218 |
| `API-R003` y `API-R004` | AC-107 a AC-109, AC-119, AC-207 |
| `API-R005` y `SEC-R009` | AC-111, AC-206, AC-208 |
| `SEC-R005` | AC-209 |
| `SEC-R008` | AC-114 |
| `SEC-R010` | AC-004, AC-115, AC-217 |
| `ARCH-R008` | AC-301 |
| `DATA-R002` y `DATA-R003` | AC-114, AC-216 |
| `DATA-R009` | AC-110, AC-215 |
| ADR-0003, el fichero y sus datos no se descuadran | AC-105, AC-106, AC-207, AC-214 |
| ADR-0017, el disco es compartido | AC-210 |
