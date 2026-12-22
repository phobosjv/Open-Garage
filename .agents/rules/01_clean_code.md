# 01 — Clean Code

## Umbrales (verificados en CI)

| Métrica | Umbral |
|---|---|
| Líneas por función | ≤ 40 |
| Líneas por fichero | ≤ 400 |
| Complejidad ciclomática | ≤ 10 |
| Parámetros por función | ≤ 5 (más, objeto de parámetros) |
| Niveles de anidamiento | ≤ 3 |

## Reglas

| ID | Regla |
|---|---|
| `CODE-R001` | Los nombres dicen qué es o qué hace, sin abreviaturas crípticas. `engine_code`, no `ec`. |
| `CODE-R002` | Una función hace una cosa y está a un solo nivel de abstracción. |
| `CODE-R003` | Nada de números o cadenas mágicas: constantes con nombre o enumeraciones. |
| `CODE-R004` | Los comentarios explican el **porqué**, nunca el qué. Un comentario que describe el código es código mal nombrado. |
| `CODE-R005` | Cláusulas de guarda antes que `else` anidados. Retorno temprano. |
| `CODE-R006` | Tipado estático en toda firma pública. `Any` requiere justificación en comentario. |
| `CODE-R007` | Sin código muerto, sin imports sin usar, sin ramas comentadas "por si acaso". Para eso está el control de versiones. |
| `CODE-R008` | Errores de dominio como excepciones propias de `shared/errors.py`. Nunca `Exception` genérica ni `except: pass`. |
| `CODE-R009` | Sin estado global mutable. La configuración se inyecta, no se importa desde cualquier sitio. |
| `CODE-R010` | Duplicación: dos veces se tolera, tres se extrae. Abstraer demasiado pronto es peor que duplicar. |
| `CODE-R011` | El dominio se nombra con el vocabulario del negocio, en inglés en el código y en español en la interfaz. |

## SOLID, aplicado con criterio

- **SRP** — Una razón para cambiar por clase o módulo.
- **OCP** — Los puntos de extensión previstos son los puertos (fuentes, OCR, LLM). No inventes otros preventivamente.
- **LSP** — Todo adaptador de un puerto debe pasar la misma suite de contrato.
- **ISP** — Puertos pequeños y específicos. Un `DocumentRepository` con veinte métodos es un olor.
- **DIP** — La aplicación depende de abstracciones; los adaptadores las implementan.

> No apliques un patrón porque exista. Si no puedes explicar qué problema concreto
> resuelve **aquí**, no lo apliques.
