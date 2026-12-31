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
| E1 | [cimientos](cimientos_spec.md) | implementado; falta AC-402, el acceso por Tailscale |
| E2 | [identity](identity_spec.md) (talleres, cuentas, roles) | implementado |
| E3 | [taxonomy](taxonomy_spec.md) (categorías) | implementado |
| E4 | [vehicles](vehicles_spec.md) (modelos y coches) | implementado |
| E18 | [customers](customers_spec.md) (clientes y sus coches) | implementado |
| E5 | [documents](documents_spec.md) (privados y compartidos, anotaciones) | implementado |
| E6 | [jobs](jobs_spec.md) (cola de trabajos) | implementado |
| E7 | [ingestion](ingestion_spec.md) (texto, OCR, y Word y Excel en PDF) | implementado |
| E8 | [search](search_spec.md) (búsqueda) y [web](web_spec.md) (primeras pantallas) | implementado |
| E9 | [web](web_spec.md) (visor, exploración y las demás pantallas del taller) | implementado |
| E10 | obd | pendiente |
| E11 | [admin](admin_spec.md) (pantallas de administración), [ops](ops_spec.md) (copias) y [system](system_spec.md) (estado del sistema y registro de administración) | en curso: hechas las partes 1 a 4: talleres y cuentas, lo común, el nombre y el logo (ADR-0026 y ADR-0027) y las copias de seguridad (ADR-0024 y ADR-0025). La parte 5, el estado del sistema y el registro de administración (ADR-0028), está especificada, el servidor ya da el estado del sistema y el registro de administración, y la web ya enseña el estado y avisa en el inicio |
| E19 | [documents](documents_spec.md), [search](search_spec.md) y [web](web_spec.md) (fechas en los documentos y avisos de lo que caduca) | en curso: el servidor ya guarda las fechas y avisa de lo que caduca (partes 2 y 3), y la web las pone al subir y al corregir y las enseña en la ficha, en las filas y al compartir (parte 4a), y avisa en la ficha del documento, en la del coche (parte 4b) y en el inicio (parte 5a), y el manual de uso lo cuenta (parte 5b); falta instalarlo |
| E12 | pwa | pendiente |

El orden de la tabla es el de construcción. Los identificadores no se renumeran: E13 a E17
ya estaban reservados para la Fase 2.

Cada módulo se instala al terminarlo en el servidor definitivo (ADR-0017). Empieza a usarse con el
MVP; hasta entonces solo tiene un taller de pruebas.

Fase 2: intervenciones · vídeos y transcripción · embeddings y RAG · asistente ·
descubrimiento heurístico de fuentes.
