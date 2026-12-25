# ADR-0022 — Entrar desde la red local, cifrado y sin Tailscale

- **Estado:** aceptado
- **Fecha:** 2026-12-25
- **Sustituye parcialmente a:** ADR-0015, en su punto 4: que la web escuche solo en el propio servidor
- **Reglas relacionadas:** `FND-R006`, `SEC-R002`, `SEC-R007`

## Contexto

ADR-0015 decidió que todos entran por Tailscale, también en casa, para que la contraseña nunca viaje
sin cifrar. Instalarlo exige permisos de administración en el servidor, y todavía no está.

Con las primeras pantallas terminadas, el propietario quiere probarlas desde sus equipos y su móvil, en
su propia red, sin esperar a eso.

## Alternativas consideradas

### A — Abrirla sin cifrar
Ventajas: se abre la dirección y ya está, sin avisos.
Inconvenientes: cualquiera conectado a la misma wifi puede leer la contraseña y los datos de clientes.
Obliga a poner `SESSION_COOKIE_SECURE=false`.

### B — Abrirla cifrada, con un certificado propio
Ventajas: todo viaja cifrado y la cookie sigue siendo segura.
Inconvenientes: ningún navegador conoce ese certificado, así que avisa la primera vez en cada equipo.

### C — Esperar a Tailscale
Ventajas: nada nuevo que mantener.
Inconvenientes: mientras tanto, solo se entra desde un equipo con acceso al servidor por SSH.

## Decisión

**Opción B**, elegida por el propietario. Es una posibilidad, no lo normal:

1. Lo que trae el repositorio no cambia: la web sigue publicada solo en el propio equipo. Abrirla a la
   red es una decisión de cada instalación, y se escribe en su `docker-compose.override.yml`.
2. **Siempre cifrada.** El puerto sin cifrar no se abre nunca a la red.
3. El certificado se crea en el servidor. Su clave no sale de él ni entra en el repositorio.
4. Solo la web. La API, el worker y Ollama siguen sin ser accesibles (`FND-R006`).
5. El puerto **no se abre en el router**. Desde fuera se entra solo por Tailscale (`SEC-R007`).

nginx atiende las dos entradas con la misma configuración, así que los límites, las cabeceras y los
registros son los mismos.

## Consecuencias

**Positivas**
- Se puede probar en el móvil desde hoy.
- Si falla Tailscale o internet, en casa queda otra forma de entrar.

**Negativas y deuda aceptada**
- Quien se acostumbra a saltarse el aviso del navegador no notará uno de verdad. Por eso conviene
  comparar la primera vez la huella del certificado, y pasar a Tailscale antes de invitar a nadie.
- Con un certificado propio, el navegador no deja guardar la copia de la aplicación. Para instalarla en
  el móvil (E12) seguirá haciendo falta Tailscale.
- El certificado caduca, y hay que renovarlo a mano.
- El criterio AC-401 de [`cimientos`](../specs/cimientos_acceptance_tests.md) vale para lo que trae el
  repositorio. En una instalación abierta a su red responde un puerto más, el cifrado de la web.

**Cuándo reconsiderar esta decisión**
- Cuando Tailscale funcione y se haya comprobado que en casa se entra sin internet (AC-402 de
  `cimientos`): entonces esta entrada sobra.
- Si alguien de fuera del taller usa la misma red.
