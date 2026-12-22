# ADR-0015 — Acceso remoto por red privada con Tailscale

- **Estado:** aceptado
- **Fecha:** 2026-12-22
- **Sustituye parcialmente a:** ADR-0008, en que el acceso remoto está desactivado por
  defecto
- **Reglas relacionadas:** `SEC-R002`, `SEC-R004`, `SEC-R007`, `FND-R006`

## Contexto

Los talleres entrarán desde fuera de casa del propietario, de forma habitual. ADR-0008
preveía reconsiderarse en ese caso. Además, desde ADR-0013 la aplicación guarda datos de
clientes.

Hay un segundo motivo: los navegadores solo permiten instalar la aplicación en el móvil y
usarla sin conexión si se sirve por **HTTPS**. La red local por HTTP no basta.

El propietario pone una condición: **no pagar nada**.

## Alternativas consideradas

### A — Tailscale
Ventajas: nada queda visible en internet; da HTTPS con certificado válido; no hay que
abrir puertos en el router.
Inconvenientes: cada persona instala una aplicación y crea una cuenta.

### B — Túnel público (ngrok)
Ventajas: basta con abrir una dirección.
Inconvenientes: la pantalla de acceso queda en internet, y toda la protección de los
datos de clientes depende de las contraseñas. El plan gratuito admite 1 GB al mes.

### C — Cloudflare Tunnel con Access
Ventajas: nadie instala nada; un código por correo protege la entrada; 50 usuarios gratis.
Inconvenientes: exige un dominio propio, que se paga; Cloudflare ve el tráfico descifrado;
limita cada envío a 100 MB; sin internet no funciona ni en casa.

### D — Abrir el router con dominio y certificado propios
Ventajas: sin terceros.
Inconvenientes: lo mismo que B, más mantener dominio, certificado y router.

## Decisión

**Opción A**, así:

1. Tailscale se instala en el mini-PC, no dentro de Docker.
2. `tailscale serve --bg 8080` publica la web por HTTPS solo dentro de la red privada.
   **Nunca** `tailscale funnel`, que la haría pública.
3. El propietario **comparte solo esa máquina** con cada persona. No ven el resto de su
   red.
4. La web escucha solo en el propio mini-PC (`FND-R006`): todos entran por la dirección
   HTTPS, también en casa. Así la contraseña nunca viaja sin cifrar.
5. `SESSION_COOKIE_SECURE=true`.

Entrar en la red privada no sustituye a la cuenta de la aplicación: hacen falta las dos.

## Consecuencias

**Positivas**
- Un desconocido no llega ni a la pantalla de acceso.
- La aplicación se puede instalar en el móvil.

**Negativas y deuda aceptada**
- Dependencia de un servicio externo para el acceso remoto. En el propio mini-PC siempre
  queda `http://localhost:8080`.
- Hay que comprobar que, sin internet, los equipos de casa siguen entrando por la
  dirección de Tailscale (criterio AC-402 de E1).
- El nombre de la máquina queda en un registro público de certificados: debe ser neutro,
  sin nombres de personas ni de talleres.
- Quien reciba el acceso necesita MagicDNS activado en su cuenta para usar el nombre.

**Límites del plan gratuito**, consultados en diciembre de 2026: 6 usuarios en la red
propia y solo uso no comercial. Compartir una máquina está disponible en todos los
planes. La documentación no aclara si quien la recibe cuenta para esos 6: hay que
comprobarlo con el primer invitado.

Fuentes: <https://tailscale.com/pricing> · <https://tailscale.com/docs/features/sharing> ·
<https://tailscale.com/docs/how-to/set-up-https-certificates> ·
<https://tailscale.com/docs/reference/tailscale-cli/serve>

**Cuándo reconsiderar**
- Si alguien no puede instalar Tailscale, se llega al límite de usuarios o algún taller
  pasa a ser un negocio. Con un dominio propio, la opción C es la siguiente a considerar.
