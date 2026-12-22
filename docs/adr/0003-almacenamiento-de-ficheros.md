# ADR-0003 — Ficheros en sistema de archivos con raíz configurable

- **Estado:** aceptado
- **Fecha:** 2026-09-05
- **Reglas relacionadas:** `DATA-R003`, `DATA-R007`, `DATA-R008`, `SEC-R008`

## Contexto

El almacenamiento previsto arranca en un SSD de 512 GB, con el requisito
explícito de **poder trasladarlo a un disco externo** cuando haga falta, sin
rehacer el sistema.

## Alternativas consideradas

### A — Binarios en la base de datos (BLOB)
Ventajas: una sola cosa que respaldar; consistencia transaccional entre metadatos
y contenido.
Inconvenientes: la base de datos crece a decenas de gigabytes; cada copia de
seguridad la copia entera; servir un PDF exige leerlo por completo a memoria.

### B — Ficheros en disco con rutas absolutas
Ventajas: simple.
Inconvenientes: mover el almacén obliga a reescribir todas las rutas de la base
de datos. Incompatible con el requisito de traslado.

### C — Ficheros en disco con raíz configurable y rutas relativas
Ventajas: mover el almacén es cambiar `STORAGE_ROOT` y copiar la carpeta; se puede
servir con lectura por bloques; la base de datos se mantiene pequeña.
Inconvenientes: la consistencia entre metadatos y ficheros no es transaccional;
la copia de seguridad debe abarcar ambos.

### D — MinIO u otro almacén compatible con S3
Ventajas: API estándar, preparado para crecer.
Inconvenientes: un servicio más y su RAM, para un beneficio nulo en una sola máquina.

## Decisión

**Opción C.** Ficheros bajo `STORAGE_ROOT`, referenciados siempre con **ruta
relativa**, organizados por fecha y hash para evitar directorios con miles de
entradas.

## Consecuencias

**Positivas**
- Trasladar el almacén a un disco externo es una operación de dos pasos.
- La base de datos se mantiene ligera y su respaldo es rápido.

**Negativas y deuda aceptada**
- Puede aparecer deriva entre metadatos y ficheros (huérfanos en un sentido u
  otro). Se compensa con una verificación de integridad en la página de estado.
- Toda copia de seguridad debe incluir base de datos **y** ficheros (`DATA-R008`).

**Riesgo de seguridad asociado**
Servir ficheros por ruta abre la puerta al *path traversal*. `SEC-R008` obliga a
resolver y validar toda ruta contra `STORAGE_ROOT`, y a que ningún parámetro de
usuario construya una ruta directamente.
