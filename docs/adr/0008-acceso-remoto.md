# ADR-0008 — Acceso restringido a la red local; exposición externa opcional y desactivada por defecto

- **Estado:** aceptado; sustituido parcialmente por ADR-0015 (acceso remoto con Tailscale)
- **Fecha:** 2026-09-05
- **Reglas relacionadas:** `SEC-R002`, `SEC-R007`

## Contexto

El uso previsto es en la red local del taller, desde el ordenador y desde el móvil
como PWA. Se planteó inicialmente exponer la aplicación con ngrok para el acceso
desde el móvil fuera de casa; tras discutirlo, se acordó que el uso será **local
por defecto** y la exposición externa, opcional.

Es una decisión con consecuencias reales: la aplicación no tiene datos de clientes
por diseño (`DATA-R001`), pero sí contiene todo el fondo documental y notas libres
que pueden acabar conteniendo cualquier cosa.

## Alternativas consideradas

### A — Solo red local
Ventajas: superficie de ataque mínima; el modelo de amenazas se reduce a la red
doméstica.
Inconvenientes: no hay acceso desde fuera.

### B — Túnel público (ngrok o similar)
Ventajas: acceso inmediato desde cualquier sitio, sin configurar nada en el router.
Inconvenientes: **la URL queda expuesta a internet.** Que sea aleatoria no es una
medida de seguridad: si se filtra por un historial, un registro o un enlace
compartido, entra cualquiera. Toda la protección recae en la autenticación de la
aplicación.

### C — Red privada tipo Tailscale o WireGuard
Ventajas: nada queda expuesto a internet; funciona igual desde el móvil; gratuito
para uso personal; cifrado extremo a extremo.
Inconvenientes: hay que instalar un cliente en cada dispositivo.

## Decisión

**Opción A como configuración por defecto.** La aplicación se sirve en la red
local y no se expone.

Cuando se necesite acceso desde fuera, la vía **recomendada es la C** (red privada).
La B queda documentada como posible pero desaconsejada, y si se usa es obligatorio:

- `SESSION_COOKIE_SECURE=true`
- Rate limiting en el login activo (`SEC-R004`)
- Contraseñas largas y únicas para todas las cuentas
- Túnel levantado solo mientras se necesita, no de forma permanente

## Consecuencias

**Positivas**
- El modelo de amenazas por defecto se mantiene acotado a la red doméstica.
- La decisión de exponer es consciente y explícita, no un efecto colateral.

**Negativas y deuda aceptada**
- Sin acceso desde fuera hasta que se configure una red privada.

**Cuándo reconsiderar**
- Si el acceso remoto pasa a ser habitual, conviene documentar la instalación de
  la red privada como parte de la puesta en marcha estándar.
