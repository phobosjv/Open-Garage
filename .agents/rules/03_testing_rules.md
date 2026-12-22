# 03 — Testing

## Pirámide

| Nivel | Qué prueba | Cómo |
|---|---|---|
| Unitario | Dominio y casos de uso | Dobles de los puertos. Sin BD, sin disco, sin red. |
| Integración | Repositorios, FTS5, filestore, migraciones | SQLite real y temporal. Sin mocks del repositorio. |
| Contrato | Puertos con varias implementaciones y esquema OpenAPI | Suite común por puerto; OpenAPI congelado. |
| E2E | Recorridos completos de usuario | Playwright. |

## Reglas

| ID | Regla |
|---|---|
| `TEST-R001` | **Los tests no se modifican para que pasen.** Si un test falla, se arregla la implementación. Cambiar un test exige justificarlo como cambio de requisito. |
| `TEST-R002` | Cada módulo aporta `<modulo>_contracts.md` y `<modulo>_acceptance_tests.md` en `docs/specs/`, y son la fuente de verdad de sus tests. |
| `TEST-R003` | El dominio se prueba sin infraestructura. Si un test de dominio necesita BD, el diseño está mal. |
| `TEST-R004` | Los tests de integración usan SQLite real y temporal. |
| `TEST-R005` | Todo adaptador de un puerto pasa la misma suite de contrato. |
| `TEST-R006` | **Sin datos reales en fixtures.** Vehículos y documentos de prueba son inventados. Nada de VINs reales ni PDFs con datos de clientes. |
| `TEST-R007` | Cada test es independiente y puede ejecutarse aislado y en cualquier orden. |
| `TEST-R008` | Un bug corregido incorpora un test de regresión que fallaba antes del arreglo. |
| `TEST-R009` | Se prueban los casos límite y de error, no solo el camino feliz: PDF corrupto, disco lleno, OCR fallido, LLM no disponible, duplicado por hash. |
| `TEST-R010` | Todo repositorio de datos privados tiene una prueba de aislamiento con dos talleres: ninguno puede leer, buscar, modificar ni borrar lo del otro. |

## Cobertura

70 % global, **100 % en `domain/`**. La cobertura es un suelo, no un objetivo:
un 90 % con tests que no comprueban nada vale menos que un 70 % con tests que sí.

## Nomenclatura

`test_<sujeto>_<condicion>_<resultado_esperado>`

```
test_document_without_category_is_rejected
test_vin_with_letter_i_is_invalid
test_search_falls_back_to_fulltext_when_strict_returns_nothing
```
