# Model cards

Una ficha por modelo o agente utilizado, ya sea en el desarrollo o dentro del
producto. Se crean cuando el modelo entra en uso y se actualizan cuando cambia.

Contenido mínimo de cada ficha:

- **Propósito** — para qué se usa exactamente en este proyecto.
- **Versión** — identificador y fecha de incorporación.
- **Dónde corre** — local o remoto; qué contenedor.
- **Datos que toca** — qué información se le envía, y cuál nunca.
- **Límites conocidos** — qué hace mal, y en qué no debe confiarse.
- **Riesgos** — qué puede salir mal y cómo se mitiga.
- **Supervisión** — quién revisa su salida y con qué criterio.

## Fichas previstas

| Fichero | Modelo | Uso | Estado |
|---|---|---|---|
| `qwen-asistente.md` | Qwen (vía Ollama) | Asistente del producto | Pendiente — Fase 2 |
| `qwen-embeddings.md` | Modelo de embeddings | Búsqueda semántica | Pendiente — Fase 2 |
| `proveedores-externos.md` | OpenAI, Anthropic, Gemini, NVIDIA (los que se activen) | Asistente del producto, opcional (ADR-0011) | Pendiente — Fase 2 |
| `agente-desarrollo.md` | Agente de IA de desarrollo | Generación de código y documentación | Pendiente |
