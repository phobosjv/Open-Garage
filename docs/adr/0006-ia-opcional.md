# ADR-0006 — La IA es opcional y vive detrás de un puerto

- **Estado:** aceptado; sustituido parcialmente por ADR-0011 (proveedores externos)
- **Fecha:** 2026-09-05
- **Reglas relacionadas:** `ARCH-R003`, `ARCH-R008`, `SEC-R013`

## Contexto

Requisito explícito: **la aplicación debe funcionar con todas sus funciones sin IA
disponible.** El asistente es una mejora, no un cimiento. Cuando esté disponible,
debe permitir localizar documentos conversando y razonar sobre síntomas de avería.

Restricciones: el modelo corre en el mismo N150 con 16 GB compartidos con OCR y
aplicación, y no debe salir nada del equipo.

## Alternativas consideradas

### A — IA integrada en el núcleo
Descartada de plano: incumple el requisito. Una aplicación cuyo buscador depende
de un modelo deja de funcionar cuando el modelo no está.

### B — API de un proveedor externo
Ventajas: mejor calidad, sin consumo local.
Inconvenientes: rompe el funcionamiento sin internet, tiene coste recurrente y
envía documentación técnica y notas fuera del taller.

### C — Modelo local tras un puerto, desactivable
Ventajas: sin conexión, sin coste, sin salida de datos; y apagarlo no rompe nada.
Inconvenientes: calidad inferior a los modelos grandes; respuestas de varios
segundos en CPU.

## Decisión

**Opción C.** El contexto `assistant` depende de `LLMPort`. El adaptador concreto
habla con **Ollama** sirviendo **Qwen** (`qwen2.5:3b-instruct` como punto de
partida; un 7B cuantizado es viable en 16 GB pero notablemente más lento).

Ollama se levanta en un perfil aparte de Docker Compose (`--profile ia`), de modo
que ni siquiera está presente si no se quiere. Con `LLM_ENABLED=false`, la
interfaz oculta el asistente y **ningún caso de uso del MVP invoca el puerto**.

Se elige Ollama frente a llama.cpp directo por la gestión de modelos y una API
estable; frente a LM Studio, por ser desatendido y contenedorizable.

## Consecuencias

**Positivas**
- El requisito de opcionalidad queda garantizado por la estructura, no por
  disciplina: no hay ruta del MVP que pase por el puerto.
- Cambiar de runtime o de modelo afecta a un solo adaptador.
- Nada sale del equipo (`SEC-R013`).

**Negativas y deuda aceptada**
- Respuestas de varios segundos, y calidad de razonamiento limitada frente a
  modelos grandes. El asistente sugiere; no diagnostica.
- El modelo ocupa RAM que compite con el OCR. Por eso el worker se mantiene en
  concurrencia 1.

**Cuándo reconsiderar**
- Si aparece hardware con GPU o un modelo pequeño sensiblemente mejor.
