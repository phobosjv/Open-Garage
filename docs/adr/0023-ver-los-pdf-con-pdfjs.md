# ADR-0023 — Los PDF se ven con pdf.js, dentro de la aplicación

- **Estado:** aceptado
- **Fecha:** 2026-12-25
- **Reglas relacionadas:** `WEB-R003`, `WEB-R004`, `WEB-R010`, `SEC-R010`, `SEC-R012`, `DOC-R006`,
  `ARCH-R008`

## Contexto

Hasta ahora, «Abrir» deja el documento en manos del navegador, en otra pestaña. En un móvil suele
descargarlo o abrirlo por la primera página, aunque la búsqueda haya encontrado la 250. Tampoco hay dónde
poner las anotaciones.

El visor tiene que:

- Abrir por una página concreta, también en un móvil corriente.
- Ampliar un esquema eléctrico sin que se vea borroso.
- Funcionar sin internet.
- No ejecutar nada de lo que lleve un documento, que puede venir de cualquier sitio.

## Alternativas consideradas

### A — El visor de cada navegador, dentro de la página
Ventajas: no añade nada.
Inconvenientes: cada uno hace una cosa. En muchos móviles no se ve nada, o solo la primera página. La web
no puede saber en qué página se está, así que no puede enseñar sus anotaciones.

### B — Que el servidor dibuje cada página
Ventajas: el móvil solo recibe una foto. Medido en el servidor: una página de texto tarda 0,1 segundos y
pesa 320 KB; un esquema A1, 0,5 segundos y 3 MB.
Inconvenientes: al ampliar hay que pedir otra foto, y no se puede seleccionar ni resaltar el texto. Y hay
que abrir documentos desconocidos en la API, la parte a la que llegan las peticiones. ADR-0019 dejó ese
trabajo en el worker, que no tiene red.

### C — pdf.js
Es el visor de Firefox, publicado como librería. Licencia Apache 2.0, con una versión nueva cada mes.
Ventajas: dibuja en el propio dispositivo, nítido a cualquier tamaño; pide solo las partes del fichero que
necesita; y conoce el texto y el índice de capítulos.
Inconvenientes: hasta 700 KB más de descarga la primera vez que se abre un documento, y una librería
grande que mantener al día.

## Lo que se ha medido

pdf.js 6.5, el 2026-12-25, con tres documentos inventados y la misma política de contenido que ya pone
nginx. Segundos hasta ver la página pedida:

| Documento | Móvil simulado, 4 veces más lento | Motor de Safari | Firefox |
|---|---|---|---|
| Manual de 400 páginas con texto, por la 250 | 3 a 4 | 1 | 1 |
| Escaneado de 300 páginas y 252 MB, por la 250 | 13 | 8 | 7 |
| Esquema A1 con 9.000 líneas | 3 | 1 | No medido |

- Una vez abierto, ir a otra página tarda medio segundo en el móvil simulado.
- La política de contenido no cambia, y no hubo ningún aviso.
- Del escaneado se descargan 25 MB, no los 252. pdf.js busca antes dónde está cada página, y en esos
  ficheros están repartidas por todo el documento. Pedir trozos más pequeños lo empeora.
- Un esquema con 60.000 líneas no se llegó a ver en 25 segundos en el móvil simulado.

Son medidas en un equipo de desarrollo. Falta probarlo en un móvil de verdad.

## Decisión

**Opción C**, con estas condiciones:

- **Solo se descarga al abrir un documento**, no al entrar en la web. Tampoco se añade a la copia de la
  aplicación que guarda el navegador.
- **Nada del documento se ejecuta.** Sin JavaScript de los PDF, sin formularios y sin el atajo que crea
  código a partir de sus letras, por el que tuvo un fallo grave en 2024 (CVE-2024-4367). La política de
  contenido lo impediría igualmente.
- **Los enlaces a otras páginas del documento funcionan. Los que llevan a internet, no** (`WEB-R010`).
- Se usa la variante para navegadores de hace unos años, y todas sus piezas salen del propio servidor.
- Las fotos no pasan por pdf.js: las dibuja el navegador, dentro del mismo visor.
- Vive en una sola carpeta de la web. El resto no sabe qué librería hay debajo.

Word y Excel se ven igual, en la versión en PDF que ya prepara el worker (ADR-0018).

## Consecuencias

**Positivas**
- Lo que encuentra la búsqueda se abre por su página, en cualquier dispositivo.
- Las anotaciones se leen y se escriben junto a la página de la que hablan.
- El servidor no trabaja más: solo entrega partes de un fichero, como ya hacía.

**Negativas y deuda aceptada**
- Un escaneado grande tarda en abrirse la primera vez. Se muestra que está cargando.
- Un fallo de seguridad de pdf.js pasa a ser nuestro. Hay que actualizarlo cuando avise la auditoría de
  dependencias (`SEC-R012`).
- En una página escaneada no se pueden resaltar las palabras encontradas: el OCR guarda qué dice, no en
  qué sitio.

**Cuándo reconsiderar esta decisión**
- Si en los móviles reales de los talleres un documento habitual tarda más de 15 segundos en abrirse, o
  el navegador se cierra por falta de memoria.
- Si hiciera falta subrayar o dibujar sobre las páginas.
