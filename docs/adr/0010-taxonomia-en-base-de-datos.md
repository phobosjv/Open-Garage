# ADR-0010 — Taxonomía jerárquica en base de datos, con semilla del sistema ampliable

- **Estado:** aceptado
- **Fecha:** 2026-09-05
- **Reglas relacionadas:** `TAX-R001`, `TAX-R002`, `DOC-R001`

## Contexto

Requisito: categorización **obligatoria** de todo documento, con una taxonomía
**fija de partida** que se pueda ampliar y modificar, incluso creando una sección
nueva en el momento de subir un documento.

## Alternativas consideradas

### A — Enumeración en código
Ventajas: simple, con validación estática.
Inconvenientes: ampliar la taxonomía exige tocar código y desplegar. Incompatible
con el requisito.

### B — Etiquetas libres
Ventajas: máxima flexibilidad.
Inconvenientes: sin estructura acabas con "frenos", "freno", "sistema de frenado"
como tres cosas distintas. Descartada en el descubrimiento a favor de una
taxonomía fija.

### C — Árbol de categorías en base de datos, con semilla marcada como del sistema
Ventajas: cumple el requisito exactamente; permite jerarquía (Motor → Distribución);
la semilla garantiza un punto de partida sensato desde el primer día.
Inconvenientes: hay que gestionar el movimiento de nodos y la reasignación al borrar.

## Decisión

**Opción C.** Tabla `category` con `parent_id`, `path`, `slug` e `is_system`.

Semilla inicial: Motor · Transmisión y embrague · Frenos · Suspensión y dirección ·
Sistema eléctrico y electrónica · Carrocería y chasis · Climatización ·
Diagnosis y códigos OBD2 · Mantenimiento y revisiones · Documentación general.

Las categorías del sistema no se borran; se pueden renombrar y se les pueden colgar
hijas (`TAX-R001`). Borrar una categoría con documentos exige reasignarlos antes
(`TAX-R002`), para que ningún documento quede sin clasificar.

## Consecuencias

**Positivas**
- La taxonomía evoluciona sin desplegar código.
- La jerarquía permite navegar de lo general a lo concreto.
- Ningún documento queda huérfano de categoría.

**Negativas y deuda aceptada**
- Sin enumeración en código no hay validación estática de categorías.
- Reorganizar el árbol con muchos documentos ya clasificados es una operación
  delicada: exige actualizar `path` en cascada y debe hacerse en transacción.

**Cuándo reconsiderar**
- Si un documento necesitara pertenecer a varias categorías a la vez, habría que
  pasar a una relación N:M. Se ha descartado por ahora: la categoría única obliga
  a decidir, y decidir es lo que mantiene ordenado el archivo.
