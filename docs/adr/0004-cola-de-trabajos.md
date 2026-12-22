# ADR-0004 — Cola de trabajos en tabla SQLite, sin broker externo

- **Estado:** aceptado
- **Fecha:** 2026-09-05
- **Reglas relacionadas:** `ARCH-R004`, `ARCH-R009`

## Contexto

Hacen falta trabajos en segundo plano para extracción de texto, OCR, indexación y,
en Fase 2, transcripción y embeddings. Deben sobrevivir a un reinicio, poder
reintentarse y no bloquear la interfaz.

## Alternativas consideradas

### A — `BackgroundTasks` de FastAPI
Ventajas: cero infraestructura.
Inconvenientes: se pierden al reiniciar; sin reintentos; comparten proceso con la
API, así que un OCR de tres minutos degrada la web. Descartada por ADR-0001.

### B — Redis + Celery / RQ
Ventajas: solución estándar, con reintentos, planificación y panel de control.
Inconvenientes: dos piezas más (Redis y el trabajador Celery), en torno a 150 MB
de RAM y una configuración considerable, para una cola que procesará unas pocas
decenas de trabajos al día.

### C — Tabla de trabajos en SQLite, con un worker que la consulta
Ventajas: sin infraestructura nueva; la cola se respalda con la propia base de
datos; el estado es inspeccionable con una consulta SQL; reintentos y errores
persistentes de forma natural.
Inconvenientes: sondeo en lugar de notificación push (latencia de segundos, aquí
irrelevante); hay que implementar la toma atómica de trabajos.

## Decisión

**Opción C.** Tabla `job` con tipo, payload, estado, intentos, error, prioridad y
marcas de tiempo. Un worker en proceso separado toma trabajos con
`UPDATE ... RETURNING` y **concurrencia 1**.

La concurrencia se fija en 1 a propósito: en un N150, dos OCRs simultáneos no
terminan antes, solo hacen que la máquina responda peor a todo lo demás.

## Consecuencias

**Positivas**
- Estado de la cola visible y depurable con SQL corriente.
- Los trabajos sobreviven a reinicios y se reintentan con retroceso exponencial.
- La página de estado muestra pendientes, en curso y fallidos con su error.

**Negativas y deuda aceptada**
- Sondeo cada pocos segundos: latencia irrelevante para tareas de minutos.
- Sin distribución entre máquinas.

**Cuándo reconsiderar**
- Si los trabajos pasan a contarse por miles al día.
- Si el procesamiento tiene que repartirse entre varios equipos.
