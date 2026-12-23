# ADR-0018 — Word y Excel se ven convertidos a PDF

- **Estado:** aceptado
- **Fecha:** 2026-12-23
- **Reglas relacionadas:** `DOC-R004`, `DOC-R014`, `ARCH-R003`, `ARCH-R008`, `PERS-R002`,
  `DATA-R010`, `SEC-R010`

## Contexto

El propietario quiere subir documentos de Word y Excel y verlos dentro de la aplicación. Un
navegador no los muestra. La conversión tiene que funcionar sin internet y caber en un servidor
con 3,9 GB de memoria compartidos con otros proyectos (ADR-0017).

Medido en ese servidor el 2026-12-23, en un contenedor sin red, con LibreOffice 26.8 y documentos
inventados, sin imágenes:

| Documento | Páginas del PDF | Tiempo |
|---|---|---|
| Word corto | 1 | 0,9 s |
| Word largo | 105 | 2,6 s |
| Excel pequeño | 1 | 0,6 s |
| Excel de 2.000 filas y 20 columnas | 114 | 2,6 s |

El proceso que más memoria usó llegó a 248 MB. LibreOffice y dos familias de letras ocupan 377 MB
de disco.

## Alternativas consideradas

### A — LibreOffice en el worker
Ventajas: es lo más fiel de lo que funciona sin internet, y no añade ningún servicio permanente.
Inconvenientes: 377 MB más en la imagen, y un programa grande que mantener al día.

### B — Un servicio de conversión aparte
Ventajas: queda aislado del resto.
Inconvenientes: es el mismo LibreOffice dentro de otro contenedor, siempre encendido.

### C — Librerías de Python
Ventajas: ocupan poco.
Inconvenientes: pierden tablas, imágenes y formato. Con Excel el resultado es peor.

### D — Un servicio de internet
Ventajas: no ocupa nada.
Inconvenientes: envía fuera documentos privados y deja de funcionar sin conexión.

### E — Que cada persona lo convierta antes de subirlo
Ventajas: no cuesta nada.
Inconvenientes: es justo lo que se quiere evitar.

## Decisión

**Opción A.** El worker convierte cada Word o Excel a PDF en segundo plano, a través de un puerto.

- **El original se guarda y se descarga tal cual.** El PDF es un derivado: se puede volver a crear
  (`DATA-R010`).
- **El documento está disponible desde que se sube** (`DOC-R004`). Hasta que termine la conversión,
  o si falla, se descarga el original.
- Un trabajo a la vez (ADR-0004), con tope de memoria y de tiempo.
- Solo `.docx` y `.xlsx`, sin macros. Al convertir no se ejecuta nada del documento ni se
  descarga nada enlazado desde él.
- Se construye en E7, junto con la extracción de texto. El PDF sirve también para buscar.
- LibreOffice va solo en la imagen del worker: la API no lo necesita.

## Consecuencias

**Positivas**
- Un solo visor, el de PDF, vale para casi todo.
- El contenido de Word y Excel se podrá buscar igual que el de un PDF.

**Negativas y deuda aceptada**
- Una hoja de cálculo ancha se reparte en varias páginas y se lee peor que en Excel. En E7 se
  probará a ajustarla al ancho.
- El resultado puede variar si el documento usa letras que el servidor no tiene.
- El worker deja de usar la misma imagen que la API.

**Pendiente de comprobar en E7**
- La memoria con documentos reales, que llevan imágenes, y el tope del contenedor.
- Que un documento con enlaces externos no provoca ninguna conexión.

**Cuándo reconsiderar**
- Si la conversión no cabe en la memoria que le quede al worker junto con el OCR.
- Si casi nadie sube Word ni Excel.
