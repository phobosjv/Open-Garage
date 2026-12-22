# ADR-0014 — Los documentos subidos son privados salvo que se compartan

- **Estado:** aceptado
- **Fecha:** 2026-12-22
- **Sustituye parcialmente a:** ADR-0012, solo en que todo documento subido es común
- **Reglas relacionadas:** `DOC-R005`, `DOC-R007`, `DOC-R008`, `WKS-R006`, `DATA-R011`,
  `DATA-R013`

## Contexto

ADR-0012 hacía común todo lo subido y confiaba en un aviso previo. Un despiste bastaba
para que la foto o la factura de un cliente la vieran todos los talleres.

## Alternativas consideradas

### A — Común por defecto, con aviso
Ventajas: la biblioteca compartida crece sola.
Inconvenientes: el error más probable es también el más dañino.

### B — Privado por defecto, compartir es un acto explícito
Ventajas: olvidarse de la opción no filtra nada.
Inconvenientes: se compartirá menos, y habrá documentos repetidos entre talleres.

### C — Preguntar siempre, sin valor por defecto
Ventajas: obliga a decidir.
Inconvenientes: una pregunta en cada subida acaba respondiéndose sin leer.

## Decisión

**Opción B.** Cada documento tiene una visibilidad:

| Visibilidad | Quién lo ve | Cómo se llega |
|---|---|---|
| Privado | Solo su taller | Todo lo que sube una persona |
| Compartido | Todos los talleres | Acción «Compartir con la comunidad», documento a documento y con confirmación |

Lo que la propia aplicación descarga de fuentes de internet es compartido desde el
principio: no contiene datos de nadie (`DOC-R007`).

El mismo filtro de visibilidad se aplica en búsqueda, exploración, visor, descarga y
asistente (`WKS-R006`).

### Duplicados

Avisar de que un fichero ya existe en el taller de otro revelaría lo que ese taller
guarda. Solo se avisa si el original es del propio taller o está compartido. En disco
puede guardarse una única copia, que se borra cuando ningún documento la usa
(`DOC-R008`).

### IA externa

Ahora un documento privado puede contener datos de clientes. Por eso sus fragmentos
**no se envían a un proveedor externo**: con IA externa, el asistente solo usa documentos
compartidos. Con el modelo local puede usar también los privados del taller.

## Consecuencias

**Positivas**
- El descuido deja de ser una fuga.
- Fotos y facturas pueden guardarse junto al coche al que pertenecen.

**Negativas y deuda aceptada**
- El índice de texto contiene documentos privados: ninguna consulta puede omitir el
  filtro (`TEST-R010`).
- Quien use IA externa tendrá que compartir un manual para poder preguntar por él.

**Pendiente de decidir en las specs**
- E5: si se puede dejar de compartir un documento, y quién edita o borra uno compartido.
- E16: si se permite enviar un documento privado concreto a la IA externa con
  confirmación expresa.

**Cuándo reconsiderar**
- Si casi nadie comparte y los mismos manuales se repiten en todos los talleres.
