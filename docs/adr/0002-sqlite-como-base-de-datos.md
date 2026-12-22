# ADR-0002 — SQLite en modo WAL como única base de datos

- **Estado:** aceptado
- **Fecha:** 2026-09-05
- **Reglas relacionadas:** `PERS-R001`–`PERS-R005`

## Contexto

Carga de lectura intensiva y escritura escasa: un usuario consulta documentos, y
puntualmente sube alguno. El único escritor sostenido es el worker, que actualiza
estados de trabajos e inserta texto extraído. Todo corre en una sola máquina.

## Alternativas consideradas

### A — PostgreSQL
Ventajas: concurrencia de escritura real, búsqueda de texto completo integrada,
herramientas de respaldo maduras.
Inconvenientes: un servicio más que administrar, respaldar y actualizar; unos
200–300 MB de RAM permanentes; copia de seguridad que ya no es "copiar un fichero".

### B — SQLite en modo WAL
Ventajas: cero administración; la base de datos es un fichero, lo que hace la
copia de seguridad trivial y coherente con el respaldo de los ficheros; FTS5
integrado; `sqlite-vec` disponible como extensión para la Fase 2; rendimiento de
lectura excelente a esta escala.
Inconvenientes: un solo escritor a la vez; sin acceso concurrente desde varias
máquinas.

## Decisión

**SQLite en modo WAL**, con `foreign_keys=ON` y `busy_timeout` configurado.

El patrón de uso —lectura intensiva, escritura escasa, una sola máquina— es
exactamente aquel en el que SQLite es la elección correcta y no un apaño. La
limitación de un único escritor se gestiona con transacciones cortas
(`PERS-R002`): en particular, el worker **no** mantiene una transacción abierta
mientras ejecuta el OCR.

Como beneficio colateral, que la base de datos sea un fichero simplifica de forma
notable la estrategia de copia de seguridad (ADR-0003 y `DATA-R008`).

## Consecuencias

**Positivas**
- Un servicio menos: menos RAM, menos superficie de fallo, menos mantenimiento.
- Copia de seguridad y restauración comprensibles y verificables a simple vista.
- FTS5 da búsqueda de texto completo con ranking BM25 sin ninguna pieza adicional.

**Negativas y deuda aceptada**
- Escrituras serializadas. Aceptable con un usuario; hay que vigilarlo si el
  worker crece en concurrencia (se mantiene en 1 deliberadamente).
- Migrar a PostgreSQL más adelante costaría trabajo. El aislamiento por
  repositorios (`ARCH-R007`) acota ese coste a la capa de adaptadores.

**Cuándo reconsiderar**
- Si aparecen errores de base bloqueada de forma recurrente en uso normal.
- Si se necesita acceso concurrente desde más de una máquina.
