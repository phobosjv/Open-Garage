# Especificaciones por módulo

Por cada contexto se generan tres documentos, **en este orden**:

| Fichero | Contenido |
|---|---|
| `<modulo>_spec.md` | Qué construye el módulo, alcance y fuera de alcance, reglas de negocio con ID |
| `<modulo>_contracts.md` | Contratos de API, interfaces y esquemas. **Fuente de verdad** (`API-R001`) |
| `<modulo>_acceptance_tests.md` | Criterios de aceptación, incluidos casos límite y de error |

Estas especificaciones **no son plantillas para rellenar a mano**: se generan de
forma incremental, un módulo cada vez, tras las preguntas necesarias y con el
bloque de respuesta obligatorio previo. Ver `CLAUDE.md`, sección 10.

## Orden previsto (roadmap del MVP)

| Épica | Módulo | Estado |
|---|---|---|
| E1 | [cimientos](cimientos_spec.md) | implementado; faltan AC-401 y AC-402 en el mini-PC |
| E2 | [identity](identity_spec.md) (talleres, cuentas, roles) | implementado; falta AC-401 en el mini-PC |
| E3 | [taxonomy](taxonomy_spec.md) (categorías) | en curso: hechas las reglas y el árbol guardado; faltan las rutas |
| E4 | vehicles | pendiente |
| E18 | customers (clientes y sus coches) | pendiente |
| E5 | documents (privados y compartidos, anotaciones) | pendiente |
| E6 | jobs | pendiente |
| E7 | ingestion (extracción, OCR, indexado) | pendiente |
| E8 | search | pendiente |
| E9 | exploración y visor | pendiente |
| E10 | obd | pendiente |
| E11 | ops (copias, estado) | pendiente |
| E12 | pwa | pendiente |

El orden de la tabla es el de construcción. Los identificadores no se renumeran: E13 a E17
ya estaban reservados para la Fase 2.

En el mini-PC no se despliega hasta llegar al MVP (decisión del propietario, 2026-12-22), y sus
comprobaciones quedan para entonces. Hasta ese momento, cada módulo se prueba con Docker en otro
equipo.

Fase 2: intervenciones · vídeos y transcripción · embeddings y RAG · asistente ·
descubrimiento heurístico de fuentes.
