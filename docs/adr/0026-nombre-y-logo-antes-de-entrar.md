# ADR-0026 — El nombre y el logo de la aplicación se ven sin sesión

- **Estado:** aceptado
- **Fecha:** 2026-12-31
- **Reglas relacionadas:** `SEC-R005`, `SEC-R010`, `IDN-R012`, `IDN-R017`, `IDN-R018`, `IDN-R019`,
  `PERS-R003`, `DATA-R003`, `WEB-R004`, `ADM-R005`, `ADM-R006`

## Contexto

El 2026-12-24 el propietario pidió poder cambiar el nombre de la aplicación y ponerle un logo. El
2026-12-31 decidió cómo:

- El nombre sale en toda la web. «Open Garage» queda solo en los manuales, que cuentan cómo funciona el
  programa.
- El logo sale en la pantalla de entrada, en la cabecera de cada pantalla y en el icono de la pestaña.
- El logo puede ser un PNG, un JPG o un WebP, y conserva su forma. Para el icono se encaja en un
  cuadrado, sin recortar nada. No se admite SVG.
- En la E12, al instalar la aplicación en un móvil, su nombre y su icono serán estos.

La pantalla de entrada y la pestaña se ven antes de tener sesión. Pero `SEC-R005` dice que toda ruta
exige sesión salvo el login y la salud, e `IDN-R012` cierra esa lista: una ruta nueva nace protegida.

Lo que ya había:

- La foto de portada de un coche se reduce en el navegador, y el servidor la vuelve a guardar. El
  servidor solo abre JPG: un PNG de 160 KB preparado a propósito ocupó más de 400 MB al abrirlo, y un WebP
  de 89 KB, más de 600 (medido el 2026-12-23, `vehicles_spec.md`). Ese PNG engaña con su tamaño: dice
  medir mucho más de lo que pesa.
- Los ficheros van al almacén del disco, nunca a la base de datos (`PERS-R003`), con una ruta relativa
  (`DATA-R003`). Las copias de seguridad llevan el almacén.
- La web no tiene el nombre escrito en cada pantalla: lo toma de `frontend/src/lib/app-name.ts`, que se
  preparó para este cambio.

## Alternativas consideradas

**A — Abrir sin sesión tres rutas de lectura: el nombre y las dos imágenes.** Dan solo lo que se ve en
la pantalla de entrada. Cambiarlos sigue exigiendo sesión y rol `admin`.

**B — Escribir el nombre y el logo en los ficheros de la web al cambiarlos**, como `index.html` o el
icono. No abre ninguna ruta. Pero la API tendría que escribir en lo que sirve nginx, que hoy va dentro
de su imagen y no cambia nunca. Al actualizar la web se perdería, y una copia restaurada no lo traería.

**C — Que la entrada siga diciendo «Open Garage», y el nombre y el logo salgan después de entrar.** No
abre nada, pero no es lo que se pidió: quien abre la dirección vería otro nombre.

## Decisión

1. **Se elige A.** En `identity` se abren sin sesión `GET /api/v1/installation`, con el nombre y las
   direcciones de las imágenes, y `GET /api/v1/installation/logo` y `GET /api/v1/installation/icon`, las
   imágenes. Cambiar el nombre, poner el logo y quitarlo exigen sesión y rol `admin`, y quedan anotados
   en `audit_log`.
2. **Son de toda la instalación, nunca de un taller.** Lo que dan esas rutas no dice nada de ningún
   taller ni de ninguna cuenta: ni quién lo cambió ni cuándo. La pantalla de cambiarlos avisa de que lo
   ve cualquiera que abra la dirección.
3. **El navegador reduce el logo y lo envía en PNG**, como mucho de 512 px de lado y sin agrandarlo. El
   PNG conserva la transparencia, que en un logo es lo normal.
4. **El servidor solo admite ese PNG pequeño.** Lee su tamaño en la cabecera del fichero antes de
   abrirlo, y rechaza el que pase de 512 px. Así, abrirlo no gasta más que unos pocos MB, aunque esté
   preparado a propósito. Lo vuelve a guardar sin nada más que la imagen, y saca de él un icono cuadrado
   con el logo entero en el centro y transparente alrededor. No se conserva lo que se envió.
5. **Sin SVG.** Un SVG es un documento que puede llevar código, y limpiarlo bien es difícil
   (`WEB-R004`).
6. **Los dos PNG van al almacén** (`PERS-R003`), con ruta relativa (`DATA-R003`). Así viajan con las
   copias de seguridad.
7. **Las imágenes se guardan en el navegador**, con una dirección que cambia con cada logo nuevo, como la
   foto de portada. Llevan `Content-Security-Policy: default-src 'none'` (`SEC-R010`).

## Consecuencias

**Positivas**

- Quien abre la dirección ve el nombre y el logo del taller, también en la pestaña.
- La E12 tendrá ya un icono cuadrado para cuando se instale en un móvil.
- La lista de rutas abiertas sigue siendo cerrada. Crece en tres, de solo lectura y sin datos de nadie.
- Abrir un logo preparado a propósito no tumba la API.

**Negativas y deuda aceptada**

- Quien llegue a la dirección sin cuenta ve el nombre y el logo. Desde fuera solo se llega por
  Tailscale (`SEC-R007`), y en la red local, si se ha abierto a ella (ADR-0022). Si el nombre lleva el de
  una persona, también lo verá: la pantalla lo avisa.
- La primera vez que un dispositivo abre la web, la pestaña puede enseñar la dirección un instante,
  hasta que llega el nombre. Después lo recuerda.
- Un logo de 512 px con muchos colores puede pasar de 1 MB, el límite de nginx para todo lo que no son
  documentos. Entonces se pide una imagen más sencilla.
- Hasta la E12, el manifiesto de la web sigue diciendo «Open Garage».

**Cuándo reconsiderar esta decisión**

- Si se pide un logo por taller, o que se vea algo más antes de entrar.
- Si un navegador deja de saber reducir una imagen.

## Cambios en las reglas al aceptarla

- `SEC-R005` nombra las rutas del nombre y el logo entre las que no exigen sesión.
- `identity` gana `IDN-R017`, `IDN-R018` e `IDN-R019`. Su prueba de rutas abiertas (AC-202) cuenta seis.
- `admin` gana `ADM-R005` y `ADM-R006`.
