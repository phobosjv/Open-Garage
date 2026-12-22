# ADR-0005 — OCR con Tesseract, bajo demanda y en segundo plano

- **Estado:** aceptado
- **Fecha:** 2026-09-05
- **Reglas relacionadas:** `DATA-R004`, `DOC-R004`

## Contexto

El parque de vehículos arranca en 1980. Buena parte de la documentación de esa
época y de los años noventa circula como PDF **escaneado**, sin capa de texto.
Sin OCR, la búsqueda de texto completo no encontraría nada en esos documentos,
que son precisamente los más difíciles de sustituir.

El hardware es un N150 sin GPU.

## Alternativas consideradas

### A — Sin OCR
Solo se indexa el texto nativo del PDF. Descartada: dejaría fuera una parte
sustancial y valiosa del fondo documental.

### B — Tesseract local
Ventajas: gratuito, sin conexión, con modelo de español maduro, empaquetable en
el contenedor.
Inconvenientes: lento en CPU (del orden de segundos por página); calidad variable
con escaneos malos o esquemas densos.

### C — Servicio de OCR en la nube
Ventajas: mejor precisión, rápido.
Inconvenientes: rompe el requisito de funcionamiento sin internet, tiene coste
recurrente y envía documentación fuera del equipo.

## Decisión

**Tesseract local** (`spa+eng`), ejecutado por el worker, **solo cuando el PDF no
tiene capa de texto aprovechable**, y siempre en segundo plano.

Se intenta primero la extracción nativa. Se recurre al OCR únicamente si el texto
extraído es inexistente o claramente insuficiente. El origen queda registrado
(`native` / `ocr`) junto al motor, su versión y la fecha, según `DATA-R004`.

El documento es consultable y descargable desde el momento de la subida, aunque
su indexación esté pendiente (`DOC-R004`): el OCR mejora la búsqueda, no
condiciona el acceso.

## Consecuencias

**Positivas**
- Los manuales escaneados antiguos pasan a ser buscables.
- Sin coste recurrente y sin salida de documentación del equipo.

**Negativas y deuda aceptada**
- Un manual de 300 páginas escaneadas puede tardar bastantes minutos. Es
  aceptable porque ocurre una sola vez y en segundo plano.
- La calidad del OCR sobre esquemas eléctricos densos será mediocre. Se acepta:
  para esos documentos el valor está en verlos, no en buscarlos por texto.
- `OCR_ENABLED=false` permite desactivarlo si molesta.

**Cuándo reconsiderar**
- Si aparece un motor local claramente mejor con un coste de CPU comparable.
