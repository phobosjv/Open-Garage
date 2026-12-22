# Criterios de aceptación — `<modulo>`

> Estos criterios son la fuente de verdad de los tests (`TEST-R002`). Se escriben
> **antes** del código. Los tests no se modifican para que pasen (`TEST-R001`).

## Camino feliz

### AC-001 — <título>
- **Dado** …
- **Cuando** …
- **Entonces** …

## Casos límite

### AC-101 — <título>
- **Dado** …
- **Cuando** …
- **Entonces** …

## Casos de error

### AC-201 — <título>
- **Dado** …
- **Cuando** …
- **Entonces** … y el usuario ve un mensaje que le dice cómo resolverlo.

## Degradación

### AC-301 — Sin IA disponible
- **Dado** `LLM_ENABLED=false`
- **Cuando** se usa el módulo
- **Entonces** funciona con normalidad y no se ofrece el asistente.

### AC-302 — Sin conexión a internet
- **Dado** que no hay salida a internet
- **Cuando** se usa el módulo
- **Entonces** todas las funciones sobre documentos ya almacenados funcionan.

## Trazabilidad

| Criterio | Regla que verifica |
|---|---|
| AC-001 | `<MOD>-R001` |
