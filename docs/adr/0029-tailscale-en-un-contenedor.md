# ADR-0029 — Tailscale en un contenedor propio

- **Estado:** aceptado
- **Fecha:** 2027-01-01
- **Sustituye parcialmente a:** ADR-0015, en sus puntos 1 y 2: dónde va Tailscale y cómo publica la
  web
- **Reglas relacionadas:** `SEC-R007`, `SEC-R015`, `FND-R006`

## Contexto

ADR-0015 instala Tailscale en el servidor, fuera de Docker, y publica la web con
`tailscale serve --bg 8080`. Al ponerlo en marcha (AC-402) aparecen tres problemas:

- Tailscale se comparte por equipos. Si está instalado en el servidor, quien recibe la invitación
  llega a todos sus puertos: SSH y, desde ADR-0017, los servicios de otros proyectos que compartan
  ese servidor. La política de acceso de Tailscale puede limitarlo, pero es una sola barrera, y un
  error en ella lo abre todo.
- Instalarlo en el servidor pide permisos de administrador y cambia su red. En un servidor
  compartido, quien instala la aplicación puede no tenerlos.
- ADR-0017 dejaba pendiente qué hacer si otro proyecto ya usa el puerto 443.

## Alternativas consideradas

### A — En el servidor (ADR-0015)
Ventajas: una sola instalación para todo el equipo; la documentación de Tailscale la cuenta paso a
paso.
Inconvenientes: los tres de arriba.

### B — En un contenedor propio, junto a la aplicación
La imagen oficial de Tailscale es un equipo más de la red privada, con su propio nombre, y llega a
la web por la red de Docker de la aplicación.
Ventajas: quien recibe la invitación solo llega a ese contenedor, que solo responde en el 443 que
publica `serve`. No ocupa ningún puerto del servidor ni pide permisos de administrador. Se arranca,
se actualiza y se quita con la aplicación. Si en el servidor hay más aplicaciones, cada una tiene el
suyo y se comparte por separado.
Inconvenientes: una imagen más que mantener al día. Y la primera conexión necesita una clave de la
consola de Tailscale: el enlace que da el contenedor para entrar con la cuenta deja de valer al
minuto.

## Decisión

**Opción B**, así:

1. Un servicio `tailscale` en `docker-compose.yml`, con el perfil `tailscale`: solo arranca si
   `.env` lo pide con `COMPOSE_PROFILES=tailscale`.
2. La imagen oficial, con la versión fija. Sin privilegios (`cap_drop: ALL` y la red en modo
   usuario), con tope de memoria y sin publicar ningún puerto.
3. `tailscale/serve.json` publica por HTTPS, solo dentro de la red privada, lo que sirve `web`.
   Deja `AllowFunnel` en falso: **nunca** `funnel` (`SEC-R007`).
4. Su identidad vive en un volumen propio. La primera vez se conecta con una clave de un solo uso
   que se escribe al arrancar. No se guarda en `.env`, que llega también a `api`, `worker` y
   `copias`, ni en el repositorio (`SEC-R015`). Tailscale la anula en cuanto se usa.
5. Su nombre sale de `TAILSCALE_HOSTNAME`. Tiene que ser neutro: queda en un registro público de
   certificados.

No cambian los puntos 3 a 5 de ADR-0015: se comparte solo ese equipo, la web sigue escuchando solo
en el propio servidor (`FND-R006`) y `SESSION_COOKIE_SECURE=true`. Tampoco que hagan falta las dos
cosas: estar en la red privada y tener cuenta en la aplicación.

Funciona así en la instalación real desde el 2027-01-01, con un invitado.

## Consecuencias

**Positivas**
- Quien recibe la invitación no llega al servidor ni a otros proyectos.
- Queda resuelto lo pendiente de ADR-0017: no importa que otro proyecto use el 443, porque el
  contenedor no ocupa puertos del servidor.
- No hace falta `sudo` para publicar la web: basta con el acceso a Docker que ya pide la
  instalación.

**Negativas y deuda aceptada**
- La versión de la imagen se sube a mano.
- Si se borra su volumen, hay que conectarlo otra vez con una clave nueva.
- La clave del equipo en la red privada caduca a los 180 días, salvo que se desactive en la consola
  de Tailscale (**Disable key expiry**).
- Dentro del servidor, el contenedor llega a la web sin cifrar. No sale de la red de Docker de la
  aplicación.
- Sigue pendiente lo de ADR-0015: comprobar que, sin internet, los equipos de casa entran por la
  dirección de Tailscale (AC-402).

Fuentes, consultadas en enero de 2027:
<https://tailscale.com/docs/features/containers/docker/docker-params> ·
<https://tailscale.com/kb/1085/auth-keys> · <https://tailscale.com/kb/1084/sharing>

**Cuándo reconsiderar**
- Si Tailscale deja de publicar su imagen oficial o el modo en usuario.
- Las de ADR-0015.
