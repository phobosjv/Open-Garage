# ADR-0001 — Monolito modular hexagonal con worker asíncrono separado

- **Estado:** aceptado
- **Fecha:** 2026-09-05
- **Reglas relacionadas:** `ARCH-R001`–`ARCH-R009`

## Contexto

Aplicación privada para un taller pequeño, autoalojada en un mini-PC N150 con
16 GB de RAM. Un usuario habitual y unos pocos conocidos. Volumen previsto: del
orden de miles de documentos.

Dos exigencias condicionan el diseño:

1. El OCR de PDFs escaneados (parque de vehículos desde 1980) y la transcripción
   de vídeos (Fase 2) son tareas de minutos en una CPU sin GPU.
2. El asistente de IA debe ser **opcional**: la aplicación tiene que funcionar
   íntegramente sin él, y también sin internet.

## Alternativas consideradas

### A — Monolito simple en un solo proceso
FastAPI con `BackgroundTasks`, SQLite, React. Un contenedor.

Ventajas: mínimo esfuerzo, despliegue trivial, nada que orquestar.
Inconvenientes: un OCR largo degrada la respuesta de la web; sin cola persistente
no hay reintentos ni supervivencia a un reinicio. Choca frontalmente con la
exigencia 1.

### B — Monolito modular hexagonal + worker separado
API y worker como procesos distintos, comunicados por una tabla de cola en SQLite.
Contextos delimitados con capas y puertos.

Ventajas: la interfaz nunca se bloquea; la cola sobrevive a reinicios y admite
reintentos; la IA y las fuentes externas quedan detrás de puertos, así que
apagarlas no rompe nada; los conectores externos son adaptadores sustituibles.
Inconvenientes: dos procesos que orquestar y una capa de indirección adicional.

### C — Stack de servicios completo
PostgreSQL + Redis + Celery + Meilisearch + MinIO.

Ventajas: escalabilidad y búsqueda superiores, herramienta especializada para
cada cosa.
Inconvenientes: en torno a 2–3 GB de RAM solo en infraestructura, sobre 16 GB que
además deben alojar OCR y un modelo local. Cinco servicios que mantener y
respaldar para un solo usuario.

## Decisión

**Opción B.**

Es la única que satisface la exigencia del procesamiento pesado sin pagar el
coste operativo de C. El aislamiento hexagonal no es ornamental aquí: es
precisamente el mecanismo que convierte la IA y las fuentes externas en piezas
opcionales en lugar de dependencias cosidas al núcleo.

C se descarta por desproporción, no por incapacidad. A escala de un usuario y
unos miles de documentos, su ventaja es teórica y su coste, real y diario.

## Consecuencias

**Positivas**
- La subida de un documento responde de inmediato; el OCR ocurre después.
- Un fallo de OCR no pierde el documento ni el trabajo: queda en cola con su error.
- Sustituir Tesseract, Ollama o un conector de fuente afecta a un solo adaptador.
- Todo el despliegue cabe en tres contenedores ligeros más uno opcional.

**Negativas y deuda aceptada**
- Un salto de indirección más que en A: hay que resistir la tentación de saltarse
  los puertos "porque es más rápido".
- La cola en SQLite no es un broker: sin distribución, sin prioridades complejas.
  Es suficiente y deliberado.

**Cuándo reconsiderar**
- Si se superan los ~50.000 documentos y la búsqueda se degrada de forma medible.
- Si aparecen usuarios concurrentes escribiendo de verdad y SQLite empieza a dar
  bloqueos observables.
- Si el procesamiento tiene que repartirse entre varias máquinas.
