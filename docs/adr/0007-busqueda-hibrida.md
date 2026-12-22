# ADR-0007 — Búsqueda estricta por defecto, texto completo bajo demanda, semántica en Fase 2

- **Estado:** aceptado
- **Fecha:** 2026-09-05
- **Reglas relacionadas:** `DATA-R010`

## Contexto

Requisito expresado con precisión: **búsqueda estricta por defecto**, con paso a
texto completo cuando la estricta no baste. Además, el asistente de Fase 2 necesita
recuperar fragmentos relevantes a partir de una descripción de síntomas, cosa que
la coincidencia léxica hace mal.

## Alternativas consideradas

### A — Solo FTS5
Ventajas: integrado en SQLite, cero infraestructura, ranking BM25, soporte de
español con eliminación de diacríticos.
Inconvenientes: sin tolerancia a erratas; no entiende que "no arranca en frío" y
"dificultad de arranque a baja temperatura" hablan de lo mismo.

### B — Meilisearch
Ventajas: tolerante a erratas, muy rápido, búsqueda mientras se escribe.
Inconvenientes: un servicio más (~100 MB de RAM), un índice más que respaldar y
mantener sincronizado.

### C — FTS5 + `sqlite-vec` para búsqueda semántica
Ventajas: ambas capacidades sin servicios adicionales; los embeddings se generan
con el mismo Ollama ya previsto; la búsqueda semántica queda naturalmente
confinada a la Fase 2, junto al asistente.
Inconvenientes: FTS5 sigue sin tolerar erratas; generar embeddings consume CPU.

## Decisión

**Opción C**, en dos tiempos:

- **MVP** — Filtros estructurados (vehículo, categoría, tipo, año) como modo por
  defecto, y FTS5 como modo de texto completo, activable cuando la búsqueda
  estricta no da resultados. Se sugiere el cambio de modo cuando la estricta
  devuelve cero.
- **Fase 2** — `sqlite-vec` sobre fragmentos de documento, para alimentar el RAG
  del asistente y ofrecer una búsqueda por descripción.

El esquema del MVP ya contempla `document_chunk` para no tener que migrar después.

Meilisearch se descarta por no añadir un servicio permanente a cambio,
esencialmente, de tolerancia a erratas: quien busca aquí conoce el vocabulario
técnico que emplea.

## Consecuencias

**Positivas**
- Cero infraestructura de búsqueda añadida.
- La progresión estricta → texto completo → semántica es coherente con cómo se
  busca de verdad.
- Índice y embeddings son derivados y reconstruibles (`DATA-R010`), así que la
  copia de seguridad no tiene que incluirlos.

**Negativas y deuda aceptada**
- Sin tolerancia a erratas en el MVP.
- Generar embeddings de todo el fondo llevará horas la primera vez. Va a la cola,
  con prioridad baja.

**Cuándo reconsiderar**
- Si las búsquedas fallidas por errata resultan frecuentes en el uso real.
