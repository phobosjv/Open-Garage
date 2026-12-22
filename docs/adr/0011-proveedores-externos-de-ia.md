# ADR-0011 — Proveedores externos de IA, opcionales y con clave de API propia

- **Estado:** aceptado
- **Fecha:** 2026-12-22
- **Sustituye parcialmente a:** ADR-0006, solo en la exclusión de proveedores externos
- **Reglas relacionadas:** `SEC-R014`, `SEC-R015`, `DATA-R011`, `DATA-R012`, `ARCH-R008`

## Contexto

ADR-0006 limitó el asistente a un modelo local para que nada saliera del equipo.
El propietario quiere poder usar también claves de API de los proveedores más
comunes: OpenAI (ChatGPT), Anthropic (Claude), Google (Gemini) y NVIDIA.

El motivo es práctico: en el N150 un modelo local responde despacio y razona peor,
y mejorarlo exige una gráfica. Un proveedor externo evita esa compra.

Sigue vigente el resto de ADR-0006: la IA es opcional, vive tras `LLMPort` y la
aplicación funciona íntegramente sin ella.

## Alternativas consideradas

### A — Un adaptador propio por proveedor
Ventajas: acceso a todas las funciones de cada uno.
Inconvenientes: cuatro integraciones y cuatro bibliotecas que mantener.

### B — Un adaptador de formato OpenAI y otro para Claude
Ventajas: el formato de OpenAI lo admiten varios proveedores, así que añadir otro
compatible es una entrada de catálogo y una clave.
Inconvenientes: las funciones exclusivas de cada proveedor quedan fuera.

### C — Pasarela intermedia (LiteLLM, OpenRouter)
Ventajas: una sola integración para muchos modelos.
Inconvenientes: otro servicio que mantener, o un tercero más que ve los datos.

## Decisión

**Opción B**, con estas condiciones:

1. **Local por defecto.** El administrador activa la IA externa y elige proveedor y
   modelo desde el panel (`SEC-R014`).
2. **Nunca se cambia sola.** Si el modelo local no responde, el asistente informa
   de que no está disponible. No pasa a un proveedor externo por su cuenta.
3. **Aviso visible.** La interfaz indica cuándo la respuesta viene de un servicio
   externo y de cuál.
4. **Claves en `.env`**, nunca en la base de datos (`SEC-R015`).
5. **Salida mínima de datos.** Solo la conversación y los fragmentos necesarios (`DATA-R011`).
6. **Embeddings siempre locales** (`DATA-R012`).
7. **Disponible para todos los usuarios** de la aplicación, no solo para el
   administrador.

La compatibilidad de cada proveedor con el formato de OpenAI se verifica al
implementar el adaptador (E16), contra su documentación vigente.

## Consecuencias

**Positivas**
- El asistente puede usarse sin gráfica.
- Cambiar de proveedor no afecta a ningún caso de uso.

**Negativas y deuda aceptada**
- Fragmentos de documentación técnica salen del equipo cuando se usa IA externa.
  La aplicación lo minimiza y lo avisa, pero no puede evitarlo.
- Sin internet, la IA externa no está disponible. El resto sigue igual.
- La búsqueda semántica sigue necesitando Ollama con un modelo de embeddings. Sin
  él, el asistente recupera documentos con FTS5.
- Las claves no viajan en la copia de seguridad: al restaurar en un equipo nuevo
  hay que volver a escribirlas en `.env`.

**Coste y condiciones de uso**

El uso de todos los usuarios se carga a las claves del propietario. Condiciones
consultadas en diciembre de 2026; hay que revisarlas antes de activar cada proveedor:

| Proveedor | Condición relevante |
|---|---|
| Gemini | En el EEE, Suiza y Reino Unido, una aplicación que se ofrece a otros usuarios solo puede usar los servicios de pago. Como la usarán amigos, hay que activar la facturación. |
| NVIDIA | El acceso gratuito es para prototipos, desarrollo y pruebas, no para dar servicio a usuarios finales. Se admite para probar modelos, no como proveedor habitual. |
| OpenAI | Prepago, independiente de la suscripción a ChatGPT. |
| Anthropic | Prepago. Algunos planes de Claude incluyen crédito mensual de API. |

Fuentes: <https://ai.google.dev/gemini-api/terms> ·
<https://forums.developer.nvidia.com/t/nvidia-nim-faq/300317> ·
<https://support.claude.com/en/articles/8977456-how-do-i-pay-for-claude-api-use>

**Pendiente de decidir en la spec de E16**
- Si hace falta un límite de uso por usuario. Mientras tanto, conviene fijar un
  tope de gasto en la consola de cada proveedor.

**Cuándo reconsiderar**
- Si un modelo local asequible iguala en calidad a los externos.
- Si un proveedor cambia sus condiciones de uso de datos.
