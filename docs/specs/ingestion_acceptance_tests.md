# Criterios de aceptación — `ingestion`

> Fuente de verdad de los tests (`TEST-R002`). Se escriben antes del código y no se
> modifican para que pasen (`TEST-R001`).

Todos los documentos de prueba son inventados y los crea la propia prueba.

## Camino feliz

### AC-001 — PDF con texto
- **Dado** un PDF de tres páginas con texto
- **Cuando** el worker lo prepara
- **Entonces** se guarda el texto de cada página en su orden, con sus tildes y origen `native`.
- **Y** el documento queda `ready`, con `has_text` y sin `is_partial`.

### AC-002 — PDF escaneado
- **Dado** un PDF cuyas páginas son imágenes de un texto en español
- **Cuando** el worker lo prepara
- **Entonces** se guardan al menos nueve de cada diez palabras, con origen `ocr`, el programa, su
  versión y la fecha.

### AC-003 — PDF mixto
- **Dado** un PDF con una página de texto y otra escaneada
- **Cuando** el worker lo prepara
- **Entonces** la primera tiene origen `native` y la segunda, `ocr`.

### AC-004 — Foto
- **Dado** una foto de una página impresa, en cada uno de los tres formatos
- **Cuando** el worker la prepara
- **Entonces** se guarda su texto con origen `ocr`.

### AC-005 — Texto
- **Dado** un TXT en UTF-8, otro en UTF-16 y otro en la codificación antigua de Windows
- **Cuando** el worker los prepara
- **Entonces** el texto conserva las tildes y la eñe en los tres.
- **Y** uno largo se guarda en trozos que, juntos, son el texto completo.

### AC-006 — Word
- **Dado** un Word con texto y una imagen
- **Cuando** el worker lo prepara
- **Entonces** tiene versión en PDF, se guarda su texto y `has_pdf` es cierto.
- **Y** al descargarlo se recibe el original, idéntico al que se subió.

### AC-007 — Excel ancho
- **Dado** un Excel de 20 columnas y 300 filas
- **Cuando** el worker lo prepara
- **Entonces** cada página de su versión en PDF contiene todas las columnas.
- **Y** se guarda el texto de todas las filas.

### AC-008 — Ver la versión en PDF
- **Dado** un Word ya preparado
- **Cuando** se pide su versión en PDF, entera o en parte
- **Entonces** responde 200 o 206 con `application/pdf`, `inline` y las mismas cabeceras de
  seguridad que el fichero.

### AC-009 — Ver cómo va
- **Dado** un documento recién subido
- **Cuando** se consulta, solo y en la lista, antes y después de prepararlo
- **Entonces** `preparation.state` es `pending` y después `ready`.
- **Y** en uno escaneado sigue `pending` hasta que termina el OCR.

### AC-010 — Volver a intentarlo
- **Dado** un documento que ha fallado
- **Cuando** cualquier cuenta de su taller lo reintenta
- **Entonces** responde 200 con el documento `pending`, y el worker lo toma con cuatro intentos por
  delante.

### AC-011 — Documentos que ya había
- **Dado** documentos subidos antes de instalar este módulo
- **Cuando** se actualiza y arranca el worker
- **Entonces** se preparan sin subirlos otra vez.

## Casos límite

### AC-101 — Disponible desde el principio
- **Dado** un documento pendiente, y otro que ha fallado
- **Cuando** se consultan y se descargan
- **Entonces** responde 200 en los dos casos.

### AC-102 — Lo rápido va antes
- **Dado** un PDF escaneado con el OCR a medias
- **Cuando** alguien sube un Word, o reintenta uno que había fallado, y termina la tanda en curso
- **Entonces** se prepara el Word y después sigue el OCR.
- **Y** las tandas no gastan intentos.

### AC-103 — Seguir donde se quedó
- **Dado** un PDF escaneado de cuatro páginas, con dos ya leídas
- **Cuando** el worker se para, de forma ordenada o por un corte, y vuelve a arrancar
- **Entonces** solo lee las otras dos.

### AC-104 — Girado
- **Dado** una página escaneada girada 90 grados, otra girada 180 y una foto con el giro anotado por
  el móvil
- **Cuando** el worker las prepara
- **Entonces** se guardan al menos nueve de cada diez palabras.

### AC-105 — Nada que leer
- **Dado** una página en blanco y una foto sin texto
- **Cuando** el worker las prepara
- **Entonces** quedan `ready`, sin `has_text` y sin `is_partial`.

### AC-106 — Texto que no sirve
- **Dado** un PDF escaneado cuya capa de texto son símbolos sin significado
- **Cuando** el worker lo prepara
- **Entonces** se lee con OCR.

### AC-107 — Límites
- **Dado** un PDF con más páginas de las que se leen, y un TXT con más texto del que se guarda
- **Cuando** el worker los prepara
- **Entonces** se guarda hasta el límite, y quedan `ready` con `is_partial`.

### AC-108 — Una página imposible
- **Dado** un PDF escaneado de tres páginas en el que la segunda da error o no termina
- **Cuando** el worker lo prepara
- **Entonces** se guardan las otras dos, y queda `ready` con `is_partial`.

### AC-109 — Word con muchas fotos
- **Dado** un Word con 40 fotos de 12 megapíxeles
- **Cuando** el worker lo prepara con 1 GB de memoria
- **Entonces** tiene versión en PDF con las 40 fotos.

### AC-110 — Excel con su propio ajuste
- **Dado** un Excel que ya dice cómo ajustarse a la página
- **Cuando** el worker lo prepara
- **Entonces** su versión en PDF respeta ese ajuste.

### AC-111 — PDF con la copia prohibida
- **Dado** un PDF que se abre sin contraseña y prohíbe copiar el texto
- **Cuando** el worker lo prepara
- **Entonces** queda `ready`, con su texto.

### AC-112 — Papelera y eliminación
- **Dado** un Word preparado
- **Cuando** se envía a la papelera, se recupera, se envía otra vez y se elimina
- **Entonces** el texto y la versión en PDF se conservan hasta que se elimina, y entonces
  desaparecen los dos.

### AC-113 — Eliminado mientras se prepara
- **Dado** un documento que el worker está preparando
- **Cuando** el responsable lo elimina
- **Entonces** el worker termina sin error, y no quedan ni texto ni versión en PDF.

### AC-114 — El mismo fichero en dos talleres
- **Dado** un documento privado ya preparado
- **Cuando** otro taller sube el mismo fichero
- **Entonces** el suyo está `pending` y se prepara aparte.
- **Y** al eliminar uno, el otro conserva su texto y su versión en PDF.

### AC-115 — Prepararlo dos veces
- **Dado** un documento ya preparado
- **Cuando** se vuelve a preparar
- **Entonces** queda igual, sin páginas repetidas.

### AC-116 — Compartido
- **Dado** un Word preparado y compartido
- **Cuando** lo consulta otro taller
- **Entonces** ve `preparation` y la versión en PDF.
- **Y** cuando se deja de compartir, ambas rutas responden 404.

### AC-117 — Leer lo que faltó
- **Dado** un documento listo al que le falta una página que no se pudo leer, y que tiene otra en
  blanco
- **Cuando** cualquier cuenta de su taller lo reintenta
- **Entonces** responde 200 con el documento `pending`, y el OCR lee solo la que faltaba.
- **Y** si ahora puede, deja de estar `is_partial`. Si además se superó un límite, lo sigue estando.

## Casos de error

### AC-201 — PDF dañado
- **Dado** un PDF cortado por la mitad
- **Cuando** el worker lo prepara
- **Entonces** queda `failed`, con el motivo `damaged` y un solo intento.

### AC-202 — PDF con contraseña
- **Dado** un PDF que pide contraseña al abrirlo
- **Cuando** el worker lo prepara
- **Entonces** queda `failed`, con el motivo `protected` y un solo intento.

### AC-203 — Sin memoria
- **Dado** un documento cuya conversión agota la memoria
- **Cuando** el worker lo prepara
- **Entonces** queda `failed`, con el motivo `too_complex` y un solo intento.
- **Y** el worker sigue en marcha y prepara el siguiente.

### AC-204 — Demasiado lento
- **Dado** una conversión que no termina
- **Cuando** llega a su tope de tiempo
- **Entonces** se cierran todos sus procesos y vuelve a la cola con el motivo `too_complex`.

### AC-205 — Disco lleno
- **Dado** un disco en el que quedarían menos de 2 GB libres
- **Cuando** el worker prepara un Word
- **Entonces** vuelve a la cola con el motivo `storage_full`, y no queda ningún fichero a medias.

### AC-206 — OCR mal instalado
- **Dado** un servidor sin Tesseract, o sin uno de sus idiomas
- **Cuando** el worker prepara un PDF escaneado
- **Entonces** vuelve a la cola, sin dar por leída ninguna página.
- **Y** cuando se arregla, se lee entero.

### AC-207 — Parar a mitad
- **Dado** una conversión o un OCR en marcha
- **Cuando** Docker pide al worker que pare
- **Entonces** para en menos de 10 segundos sin dejar procesos, y el intento no cuenta.

### AC-208 — Enlaces y fórmulas que salen fuera
- **Dado** un Word y un Excel que enlazan una dirección de internet y un fichero del servidor
- **Cuando** el worker los prepara
- **Entonces** no se abre ninguna conexión, y el PDF no contiene nada de ese fichero.

### AC-209 — Sin versión en PDF
- **Dado** un Word pendiente, un PDF, y un Word privado de otro taller
- **Cuando** se pide su versión en PDF
- **Entonces** responde 404 en los tres casos.

### AC-210 — Quién puede reintentar
- **Dado** un documento fallido compartido por otro taller, uno privado de otro taller y alguien sin
  sesión
- **Cuando** se intenta reintentar
- **Entonces** responde 403, 404 y 401, y la cola no cambia.
- **Y** si es `admin`, tampoco puede.

### AC-211 — Reintentar uno que no ha fallado
- **Dado** un documento pendiente y otro listo, sin páginas por leer
- **Cuando** su taller los reintenta
- **Entonces** responde 200 y no cambia nada.

### AC-212 — Aislamiento entre talleres
- **Dado** dos talleres con documentos preparados
- **Cuando** uno intenta leer, guardar o borrar el texto del otro
- **Entonces** no puede, y la base de datos rechaza un texto con el taller equivocado (`TEST-R010`).

### AC-213 — Registros
- **Dado** documentos con título, nombre y texto inventados, que se preparan bien y mal
- **Cuando** se revisan los registros
- **Entonces** no aparece ninguno de los tres, ni la ruta del fichero.

### AC-214 — Claves a salvo
- **Dado** un worker con claves en su configuración
- **Cuando** ejecuta un programa externo
- **Entonces** ese programa no las recibe.

## Sin internet y sin IA

### AC-301 — Sin conexión
- **Dado** `LLM_ENABLED=false` y el worker sin red
- **Cuando** prepara un documento de cada formato
- **Entonces** todos quedan `ready`.

### AC-302 — OCR desactivado
- **Dado** `OCR_ENABLED=false`
- **Cuando** se preparan un PDF con texto y otro escaneado
- **Entonces** el primero queda como siempre, y el segundo, `ready` con `is_partial`.
- **Y** al activarlo, el segundo se lee sin subirlo otra vez.

## Comprobaciones en el servidor

### AC-401 — Con la memoria justa
- **Dado** el worker instalado con 1 GB
- **Cuando** prepara un Word con 100 fotos, un Excel de 100.000 filas y un PDF escaneado de 20
  páginas
- **Entonces** los tres quedan `ready`.
- **Y** la aplicación y los demás proyectos siguen en marcha, sin reiniciarse.

## Cómo se comprueba cada uno

| Criterios | Dónde |
|---|---|
| Qué texto es aprovechable, límites y estado de un documento | `backend/tests/unit/`, sin base de datos (`TEST-R003`) |
| AC-001 a AC-302 | `backend/tests/integration/`, con SQLite real |
| Los que usan LibreOffice, Tesseract o poppler | Dentro de la imagen del worker. Donde no estén instalados, la prueba se omite y lo dice |
| AC-109, AC-203 y AC-401 | En el servidor, con el tope de memoria puesto |

## Trazabilidad

| Regla | Criterios |
|---|---|
| `ING-R001` | AC-006, AC-109, AC-112, AC-115 |
| `ING-R002` | AC-001, AC-002, AC-003, AC-004, AC-106 |
| `ING-R003` | AC-102 |
| `ING-R004` | AC-103 |
| `ING-R005` | AC-001, AC-002, AC-003 |
| `ING-R006` | AC-107, AC-108 |
| `ING-R007` | AC-208, AC-301 |
| `ING-R008` | AC-203, AC-204, AC-401 |
| `ING-R009` | AC-010, AC-117, AC-210, AC-211 |
| `ARCH-R008` | AC-206, AC-301, AC-302 |
| `DATA-R002` | AC-213 |
| `DATA-R004` | AC-002 |
| `DOC-R004` | AC-101 |
| `DOC-R008` | AC-114 |
| `DOC-R012` | AC-112, AC-113 |
| `DOC-R014` | AC-001, AC-004, AC-005, AC-006, AC-007 |
| `JOB-R004` | AC-201, AC-202, AC-203, AC-204, AC-205 |
| `JOB-R005` | AC-102, AC-103, AC-207 |
| `PERS-R004` | AC-011 |
| `SEC-R010` | AC-008, AC-208 |
| `SEC-R015` | AC-214 |
| `WKS-R001` | AC-212 |
| `WKS-R004` | AC-114, AC-209, AC-210 |
| `WKS-R006` | AC-116 |

AC-005, AC-104, AC-105, AC-110 y AC-111 comprueban los apartados «Qué se hace con cada formato» y
«Casos particulares» de la especificación. AC-009, el campo `preparation` de los contratos.
