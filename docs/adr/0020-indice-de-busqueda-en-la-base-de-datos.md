# ADR-0020 — El índice de búsqueda lo mantiene la base de datos, junto a los documentos

- **Estado:** aceptado
- **Fecha:** 2026-12-24
- **Reglas relacionadas:** `WKS-R006`, `DOC-R006`, `DATA-R010`, `PERS-R002`, `ARCH-R002`,
  `SEA-R001` a `SEA-R010`

## Contexto

ADR-0007 eligió FTS5, el buscador que trae SQLite. Quedaban dos cosas por decidir: quién actualiza
el índice cuando cambia un documento, y en qué parte del código vive la búsqueda. La arquitectura
inicial preveía un contexto `search` que indexaría al terminar cada extracción.

Desde entonces se ha visto que:

- Buscar documentos necesita lo mismo que ya tiene `documents`: el filtro de lo que ve cada taller
  (`WKS-R006`), los filtros de su lista y la ficha que se muestra.
- El texto cambia por muchos caminos: al preparar un documento, con cada página que lee el OCR, al
  reintentar y al eliminar. También cambian el título, la descripción y las anotaciones.
- Los coches y los clientes se buscan entre los del taller, que son pocos. No necesitan índice.

Medido en el servidor el 2026-12-24, con el tope de memoria de la API (320 MB) y 31.080 páginas
inventadas de unas 380 palabras:

| Operación | Tiempo |
|---|---|
| Buscar una referencia que está en una sola página | 1 ms |
| Buscar una palabra que está en casi todas, por relevancia | 0,11 s |
| Buscar cuatro palabras muy frecuentes, por relevancia | 0,10 s |
| Guardar un documento de 300 páginas, sin índice y con él | 0,01 s y 0,1 s |
| Guardar uno de 5.000 páginas, sin índice y con él | 0,3 s y 4,5 s |
| Borrar 3.000 páginas | 1 s |
| Borrarlas con la opción `secure-delete` del índice | 63 s |

La base de datos ocupaba 164 MB, de los que unos 75 eran el propio texto.

## Alternativas consideradas

### Quién actualiza el índice

**A — Un evento de dominio.** Cada operación que cambia un texto avisa, y quien escucha indexa. Es lo
previsto. Pero basta con olvidar un aviso para que el índice deje de coincidir, sin que nadie lo
note.

**B — Un trabajo en la cola.** No alarga ninguna escritura. Pero el documento tarda en aparecer, y
uno eliminado seguiría saliendo hasta que le llegara el turno.

**C — La propia base de datos, con disparadores.** El índice cambia en la misma operación que el
texto, venga de donde venga. A cambio, hay lógica que no está en Python, y guardar un documento
enorme tarda más.

### Dónde vive la búsqueda

**D — En un contexto `search`.** Es lo previsto. Pero no puede importar nada de `documents`
(`ARCH-R002`), así que habría que repetir los filtros y la ficha, y mantener a la vez dos filtros de
visibilidad.

**E — En cada contexto, lo suyo.** `documents` busca documentos, `vehicles` coches y `customers`
clientes. La pantalla junta las tres respuestas.

## Decisión

**C y E.**

- El índice del texto lee el que ya está guardado, sin copiarlo, y lo actualizan disparadores de
  SQLite que crea una migración. Hay otro para los datos del documento y otro para las anotaciones
  (`DOC-R006`).
- Lo que ve cada taller se decide **al buscar**, con el mismo filtro que usa la lista. El índice no
  guarda si un documento está compartido: compartirlo o dejar de hacerlo tiene efecto al momento.
- El contexto `search` desaparece. Un único filtro de visibilidad vale más que una carpeta por
  concepto: es lo que separa a los talleres.
- Las palabras se interpretan en un solo sitio, `shared/`, que usan los tres contextos.
- `secure-delete` se activa solo en el índice de anotaciones, que es pequeño.

La decisión de ADR-0007 no cambia: estricta por defecto, dentro del texto si hace falta, y por
significado en la Fase 2.

## Consecuencias

**Positivas**
- El índice no puede quedarse atrás, y no hay nada que sincronizar.
- Un documento se encuentra en cuanto se guarda, y deja de encontrarse en cuanto se elimina.
- No hay una segunda versión del filtro que separa a los talleres.

**Negativas y deuda aceptada**
- Los disparadores están en una migración. Quien cambie esas tablas tiene que tenerlos en cuenta.
- Mientras se guarda un documento de miles de páginas, los demás que quieran escribir esperan unos
  segundos. El límite de espera es de 10.
- Al eliminar un documento, el texto se sobrescribe, pero alguna palabra suelta suya puede seguir en
  el índice hasta que SQLite lo reorganice. No se puede leer ni buscar desde la aplicación.
- `documents` crece. Si llega a ser difícil de seguir, la búsqueda es lo primero que se separaría.

**Cuándo reconsiderar esta decisión**
- Si guardar un documento hace fallar otras escrituras por esperar demasiado.
- Si una búsqueda corriente pasa de 1 segundo.
- Si en la Fase 2 el asistente necesita una búsqueda que no quepa en `documents`.
