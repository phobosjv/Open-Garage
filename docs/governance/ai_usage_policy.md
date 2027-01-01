# Política de uso de IA en el desarrollo

- **Estado:** vigente
- **Fecha:** 2026-09-05

## Principio rector

> La IA no impone la arquitectura en solitario: propone opciones, las compara con
> criterio y ayuda a elegir. Una vez la decisión es conjunta y queda definida, la
> IA ejecuta sobre ella y no la altera de forma unilateral.

## Dónde se usa asistencia de IA

| Actividad | Nivel de asistencia | Supervisión |
|---|---|---|
| Exploración de alternativas de arquitectura | Alta: propone y compara | La decisión final es humana y se registra como ADR |
| Redacción de specs, contratos y criterios de aceptación | Alta, con preguntas previas | Revisión humana antes de aprobar |
| Implementación de casos de uso y adaptadores | Alta | Revisión humana antes de fusionar |
| Escritura de tests | Alta | Revisión humana; los tests no se relajan para que pase el código |
| Migraciones de base de datos | Media | Revisión obligatoria; se prueban sobre copia |
| Traducción del catálogo de códigos de avería | Alta: traduce los datos de partida | Glosario fijo, comprobaciones automáticas, una muestra revisada por el propietario y aviso en la aplicación (ADR-0030) |
| Decisiones de seguridad | Baja: propone, no decide | Decisión humana explícita |
| Copias de seguridad y restauración en producción | Nula en ejecución | Solo el humano ejecuta |

## Supervisión

Nada generado por IA llega a `main` sin lectura humana. Única excepción: la traducción del
catálogo de códigos de avería, que son cientos de miles de palabras. La lee una muestra, la
comprueban pruebas automáticas y la aplicación avisa de que es automática (ADR-0030). El criterio operativo es
el del recordatorio de `CLAUDE.md`: **colaborador junior muy productivo pero poco
fiable**. Se lee dos veces antes de fusionar.

Antes de generar cualquier código, la IA emite el bloque obligatorio con la spec
usada, las reglas aplicadas, la lista cerrada de ficheros, las suposiciones y las
preguntas pendientes. Si hay preguntas pendientes, no continúa.

## Datos que la IA no puede usar nunca

| Prohibido | Motivo |
|---|---|
| Contenido de `.env` o cualquier secreto real | `SEC-R006` |
| Base de datos de producción o sus volcados | Contiene datos de clientes |
| Documentos reales del repositorio como ejemplo o fixture | `TEST-R006` |
| VINs y matrículas reales | `DATA-R002` |
| Cualquier dato personal de una persona identificable | `DATA-R013` |

Los ejemplos, fixtures y datos de prueba son **inventados**.

## IA dentro del producto

El asistente que la aplicación ofrece al usuario final es una función distinta de
esta política, y se rige por:

- Es **opcional**. La aplicación funciona íntegramente sin él (ADR-0006).
- Corre **en local por defecto**. El administrador puede activar un proveedor
  externo; la interfaz avisa cuando se usa (`SEC-R014`, ADR-0011).
- A un proveedor externo solo van la conversación y los fragmentos necesarios
  (`DATA-R011`).
- Solo consulta documentos ya presentes en el repositorio.
- **Sugiere, no diagnostica.** La interfaz deja claro que sus respuestas son
  orientativas y que la responsabilidad técnica es del mecánico. Un error de
  diagnóstico en un sistema de frenado tiene consecuencias físicas, y la
  aplicación no debe presentar la salida de un modelo, local o externo, como una
  conclusión.

## Revisión

Esta política se revisa cuando cambie el modelo usado, cuando el asistente amplíe
sus capacidades, o cuando se detecte un incumplimiento.
