# ADR-0027 — El logo de Open Garage viaja con la web, y sale cuando no hay otro

- **Estado:** aceptado
- **Fecha:** 2026-12-31
- **Completa a:** ADR-0026, en lo que se ve cuando el `admin` no ha puesto logo. Lo demás de ADR-0026
  sigue igual.
- **Reglas relacionadas:** `ADM-R005`, `ADM-R006`, `IDN-R017`, `IDN-R019`, `WEB-R003`, `PERS-R003`

## Contexto

El 2026-12-31, con la parte 3 de la E11 ya hecha en la web, el propietario envió el logo de Open Garage:
las letras «OG» con un coche, sobre azul marino. Pidió que el nombre «Open Garage» y ese logo sean lo
que se ve por defecto, y que así esté en el repositorio. Decidió además:

- El logo va recortado alrededor de la marca, en una placa azul marino con las esquinas redondeadas y
  transparente por fuera. Quitarle el fondo no sirve: la «C» y el coche son blancos, y desaparecerían
  sobre el gris claro de la web.
- Siempre hay logo: el que ponga el `admin` o el de Open Garage. Quitar el suyo vuelve al de Open Garage.
- El icono de la pestaña y el del móvil al instalar la web pasan a ser el logo, en cuadrado. El llavero
  azul que había desaparece.
- El logo va también en la portada de los dos manuales y arriba del README del repositorio.

Lo que había:

- Con ADR-0026, sin logo la entrada y la cabecera no llevaban imagen, y la pestaña llevaba el llavero de
  `favicon.svg`.
- El servidor guarda el logo del `admin` en el almacén, y dice `logo_url: null` cuando no hay.
- El manifiesto de la web nombra tres iconos para el móvil que nunca se llegaron a hacer
  (`frontend/public/icons/`).
- Los ficheros de la web van dentro de la imagen de nginx, y el navegador los guarda para abrirla sin
  conexión con el servidor.

## Alternativas consideradas

**A — El logo de Open Garage viaja con la web**, como un fichero más, igual que el llavero. El servidor
no cambia: sin logo propio sigue diciendo que no hay, y la web pone el de Open Garage.

**B — El servidor empieza con el logo de Open Garage en el almacén.** Una migración lo copiaría allí, y
volver a él sería ponerlo otra vez. Pero la imagen del servidor tendría que llevarlo, una migración
escribiría en el almacén, y cada copia de seguridad lo llevaría aunque nadie lo haya cambiado.

**C — Seguir con el llavero**, y que el `admin` suba el logo si lo quiere. No es lo que se pidió.

## Decisión

1. **Se elige A.** La web lleva `logo-open-garage.png` y los iconos en `frontend/public/`. Sin logo
   propio, enseña el de Open Garage en la entrada, en la cabecera y en la pestaña. Las rutas de
   `identity` no cambian.
2. **El logo es una placa** con las esquinas redondeadas y transparente por fuera, de 512 px de ancho.
   Para la pestaña y el móvil, la marca va centrada en un cuadrado azul marino con las esquinas
   redondeadas. El icono del móvil que Android recorta a su gusto (`maskable`) es el cuadrado entero,
   sin redondear, con la marca dentro de la zona que no recorta.
3. **Se borra `favicon.svg`.** El navegador guarda el logo y los iconos para abrir la web sin conexión,
   como guardaba el llavero.
4. **«Quitar logo» pasa a ser «Volver al de Open Garage».** Pregunta antes y borra el logo propio, como
   hasta ahora.
5. **Los manuales llevan siempre el logo de Open Garage en la portada**, aunque el `admin` haya puesto
   otro: cuentan cómo funciona el programa (`ADM-R005`).

## Consecuencias

**Positivas**

- Una instalación nueva se ve con su logo desde el primer momento, sin que nadie lo suba.
- Al instalar la web en un móvil ya tiene un icono de verdad.
- El servidor, sus rutas y las copias de seguridad no cambian.

**Negativas y deuda aceptada**

- El logo de Open Garage se descarga la primera vez que cada dispositivo abre la web. Después lo tiene
  guardado.
- Con un logo propio, el icono al instalar la web en el móvil sigue siendo el de Open Garage, porque el
  manifiesto es fijo. Cambiarlo es de la E12.
- Ya no se puede dejar la aplicación sin logo.

**Cuándo reconsiderar esta decisión**

- Si se pide poder dejarla sin logo.
- Si cambia el logo de Open Garage: se cambian sus ficheros en la web y se vuelven a generar los
  manuales.

## Cambios en las reglas al aceptarla

- `ADM-R005` añade que los manuales llevan el logo de Open Garage en la portada.
- `ADM-R006`: si nunca ha visto el nombre y el logo y no llegan, la web dice «Open Garage», con su logo.
- `admin` cambia AC-012 y AC-108, y gana AC-013.
