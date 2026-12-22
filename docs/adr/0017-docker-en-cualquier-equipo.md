# ADR-0017 — Docker en cualquier equipo; la IA local, solo donde quepa

- **Estado:** aceptado
- **Fecha:** 2026-12-22
- **Sustituye parcialmente a:** ADR-0001, ADR-0004, ADR-0005, ADR-0006 y ADR-0011, solo en
  que el equipo es un mini-PC N150 con 16 GB. Donde ADR-0015 dice «mini-PC», léase «servidor»
- **Reglas relacionadas:** `SEC-R007`, `FND-R006`, `ARCH-R008`, `SEC-R014`, `DATA-R011`, `DATA-R012`

## Contexto

El proyecto se diseñó para un mini-PC N150 con 16 GB de RAM dedicado a la aplicación. El
propietario dispone ya de un servidor en casa con Docker, donde la aplicación funciona desde
E2, y decide que sea el definitivo.

Medido el 2026-12-22: máquina virtual x86_64 con 4 procesadores, 3,9 GB de RAM sin memoria de
intercambio (unos 2,6 GB libres) y 58 GB de disco libres. La comparten otros proyectos del
propietario. La aplicación ocupa en reposo unos 100 MB, y entrar tarda 0,2 segundos.

## Alternativas consideradas

### A — Mini-PC N150 dedicado
Ventajas: 16 GB para la aplicación, con sitio para un modelo de IA local.
Inconvenientes: otro equipo que comprar, mantener y tener encendido.

### B — Cualquier equipo con Docker, y hoy el servidor que ya está en marcha
Ventajas: sin coste; se prueba cada módulo donde va a funcionar; se puede trasladar a un equipo
más potente sin cambiar la aplicación.
Inconvenientes: hoy, cuatro veces menos memoria, y un exceso afecta a los demás proyectos.

## Decisión

**Opción B**, elegida por el propietario. La aplicación solo da por hecho que hay Docker.

**La IA depende del equipo donde se instale:**

| Equipo | Asistente (Fase 2) |
|---|---|
| Potente, con tarjeta gráfica | Modelo local con Ollama |
| Sin esas condiciones, como el servidor actual | Proveedor externo, con claves de API |
| Cualquiera, sin configurar nada | Desactivado; todo lo demás funciona igual |

La elección la hace el administrador. Las reglas de ADR-0011 no cambian: la IA externa está
apagada mientras no la active, la interfaz avisa de su uso y nunca se pasa de local a externa
de forma automática.

**En el servidor actual**, para convivir con lo demás:

- **Cada contenedor lleva un tope de memoria.** Sin memoria de intercambio, un exceso haría que
  el sistema cerrase procesos de otros proyectos.
- **La web se compila fuera.** Construirla allí es lo que más memoria consume.
- **El puerto se elige entre los libres** y sigue abierto solo en el propio servidor
  (`FND-R006`).
- Esos ajustes van en un `docker-compose.override.yml` que vive solo en el servidor.

No cambian Tailscale (ADR-0015), el OCR con un trabajo a la vez (ADR-0004) ni que la IA sea
opcional (ADR-0006).

## Consecuencias

**Positivas**
- El MVP no supone mudanza: la instalación de pruebas es la que se usará.
- Los límites reales se ven módulo a módulo, no al final.

**Negativas y deuda aceptada**
- **En el servidor actual el asistente será externo.** Tendrá coste por uso o los límites de un
  plan gratuito, y no podrá usar los documentos privados: a un proveedor solo se envían
  fragmentos de los compartidos (`DATA-R011`).
- Los embeddings se generan siempre en local (`DATA-R012`), también con un proveedor externo. Hay
  que comprobar en la Fase 2 que un modelo pequeño cabe en este servidor. Si no, la búsqueda por
  significado no estará disponible en él; la de texto completo, sí.
- El disco pone el límite a los documentos: 58 GB son unos 5.000 de 10 MB, si la copia de
  seguridad va a otro sitio.
- Quien administra el servidor o sus otros proyectos con acceso a Docker puede leer los datos.
- Lo que se prueba y lo que se usa es la misma instalación. Las pruebas con datos se hacen en
  un contenedor aparte.

**Pendiente antes del MVP**
- Instalar Tailscale. Si otro proyecto ya usa el puerto 443, hay que comprobar si se puede
  publicar en otro (AC-402).
- Copias de seguridad en otro disco o equipo (E11).
- Medir el OCR con documentos reales y ajustar su tope de memoria (E7).

**Cuándo reconsiderar**
- Si la aplicación pasa a un equipo con gráfica: entonces, IA local.
- Si el OCR no cabe con el tope que le quede, o hace que los demás proyectos vayan lentos.
- Si queda menos del 20 % del disco.
