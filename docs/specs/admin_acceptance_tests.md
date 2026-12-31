# Criterios de aceptación — `admin`

> Estos criterios son la fuente de verdad de los tests (`TEST-R002`). Se escriben
> **antes** del código. Los tests no se modifican para que pasen (`TEST-R001`).

Son los de las partes 1 y 3. Los de las demás se añaden al detallar cada una.

## Camino feliz

### AC-001 — Crear un taller
- **Dado** un `admin`
- **Cuando** crea «Taller Sur» con `paco` de responsable
- **Entonces** ve la invitación, con la dirección, el usuario, la contraseña temporal y hasta cuándo vale.
- **Y** el taller sale en la lista.
- **Y** `paco` entra con esa contraseña, elige la suya y ve «Taller Sur», vacío.

### AC-002 — Copiar y enviar la invitación
- **Dado** una invitación a la vista
- **Cuando** se pulsa «Copiar»
- **Entonces** el texto entero queda copiado y se dice.
- **Y** en un dispositivo que lo permite, «Enviar» abre su menú de compartir con ese mismo texto.

### AC-003 — Cambiar el nombre de un taller
- **Dado** un taller
- **Cuando** el `admin` le pone otro nombre
- **Entonces** sale con él en su pantalla y en la lista, y también lo ve su gente al volver a abrir la web.

### AC-004 — Desactivar y reactivar un taller
- **Dado** un taller con alguien dentro
- **Cuando** el `admin` elige desactivarlo
- **Entonces** se le pregunta, diciendo que nadie de ese taller podrá entrar y que no se borra nada.
- **Y** al confirmar, a quien estaba dentro se le pide entrar, y no puede.
- **Y** al reactivarlo, vuelve a entrar con su contraseña de siempre y todo sigue ahí.

### AC-005 — Un responsable ha olvidado su contraseña
- **Dado** un taller con un responsable
- **Cuando** el `admin` restablece su contraseña desde la pantalla del taller
- **Entonces** se le pregunta antes, diciendo que se cerrará su sesión, y al confirmar ve una invitación
  nueva.
- **Y** la contraseña anterior deja de servir.
- **Y** con la cuenta o el taller desactivados no se ofrece.

### AC-006 — Añadir una cuenta a tu taller
- **Dado** un responsable
- **Cuando** añade a `lola`
- **Entonces** ve su invitación, y la cuenta sale en la lista con «Contraseña temporal sin cambiar».
- **Y** `lola` entra, elige su contraseña y ve los coches de ese taller. La lista ya no lo dice.

### AC-007 — Añadir otro responsable
- **Dado** un responsable
- **Cuando** añade una cuenta y marca que será responsable
- **Entonces** antes de crearla se explica qué podrá hacer, y quien entra con ella ve «Cuentas de tu
  taller» en el menú.

### AC-008 — Desactivar y reactivar una cuenta
- **Dado** una cuenta del taller con la sesión abierta
- **Cuando** el responsable la desactiva y confirma
- **Entonces** su sesión se cierra, no puede entrar y la lista lo dice. Lo que hizo sigue en el taller.
- **Y** al reactivarla, vuelve a entrar.

### AC-009 — El manual de administración
- **Dado** un `admin`
- **Cuando** lo elige en «Administración»
- **Entonces** se abre en otra pestaña.

### AC-010 — Cambiar el nombre de la aplicación
- **Dado** un `admin` en «Nombre y logo»
- **Cuando** escribe «Talleres Ruiz» y guarda
- **Entonces** la pestaña lo dice en el acto, y la siguiente invitación empieza por él.
- **Y** quien abre la dirección sin haber entrado lo ve en la pantalla de entrada y en la pestaña.

### AC-011 — Poner un logo
- **Dado** un `admin` con una foto del móvil de 4000 × 3000 px
- **Cuando** la elige como logo
- **Entonces** la web envía un PNG de 512 × 384 px.
- **Y** el logo sale en la pantalla de entrada, en la cabecera y en el icono de la pestaña.

### AC-012 — Volver al logo de Open Garage
- **Dado** un logo propio
- **Cuando** el `admin` elige «Volver al de Open Garage» y lo confirma
- **Entonces** la entrada, la cabecera y la pestaña enseñan el de Open Garage, y el servidor dice que no
  hay logo propio.

### AC-013 — Sin logo propio, el de Open Garage
- **Dado** una instalación sin logo propio
- **Cuando** se abren la pantalla de entrada y cualquier otra
- **Entonces** sale el logo de Open Garage, grande en la entrada y pequeño en la cabecera, y su icono en
  la pestaña.
- **Y** «Nombre y logo» lo enseña con «Poner otro logo», sin «Volver al de Open Garage».

## Casos límite

### AC-101 — Listas largas
- **Dado** más talleres o cuentas de los que caben en una página
- **Cuando** se pulsa «Ver más»
- **Entonces** salen los siguientes, sin repetir ninguno.

### AC-102 — La invitación no vuelve
- **Dado** una invitación a la vista
- **Cuando** se sale de la pantalla, se recarga o se vuelve atrás
- **Entonces** la contraseña ya no está en ningún sitio: ni en la página, ni en la dirección, ni en lo que
  guarda el navegador.

### AC-103 — Desde el propio servidor
- **Dado** un `admin` que ha entrado por `localhost`
- **Cuando** crea un taller
- **Entonces** la invitación no lleva dirección, y se le avisa de que la añada.

### AC-104 — La cuenta propia y la de administración
- **Dado** la lista de cuentas de un taller
- **Cuando** se mira la propia, o una `admin`
- **Entonces** no se ofrece desactivarla ni restablecer su contraseña.
- **Y** el `admin` no ve cómo desactivar su propio taller.

### AC-105 — Dos veces seguidas
- **Dado** el formulario de crear un taller o una cuenta
- **Cuando** se pulsa el botón varias veces seguidas
- **Entonces** se crea uno solo.

### AC-106 — Textos largos y pantallas pequeñas
- **Dado** un taller con un nombre de 80 letras y un usuario de 32
- **Cuando** se ven en un móvil pequeño con la letra al doble
- **Entonces** no se corta nada ni hay que desplazarse de lado.

### AC-107 — Sin que asome «Open Garage»
- **Dado** un dispositivo que ya ha abierto la web
- **Cuando** la vuelve a abrir
- **Entonces** el nombre y el logo salen desde el primer momento.

### AC-108 — El servidor no da el nombre
- **Dado** que `GET /installation` falla
- **Cuando** se abre la web
- **Entonces** usa el nombre y el logo que recuerda. Si nunca los ha visto, dice «Open Garage», con su
  logo.

### AC-109 — Un logo alargado y transparente
- **Dado** un PNG transparente de 1200 × 300 px
- **Cuando** se pone como logo
- **Entonces** la web lo envía de 512 × 128 px, con su transparencia.
- **Y** en la entrada y en la cabecera no se deforma ni se corta.

### AC-110 — Nombre largo en una pantalla pequeña
- **Dado** un nombre de 40 letras y un logo alargado
- **Cuando** se ven la pantalla de entrada y la cabecera en un móvil pequeño con la letra al doble
- **Entonces** no se corta nada ni hay que desplazarse de lado.

## Casos de error

### AC-201 — Nombre ocupado
- **Dado** un nombre de taller o de usuario que ya existe
- **Cuando** se intenta crear
- **Entonces** se dice junto a su campo, no se pierde el otro, y no se dice en qué taller está.

### AC-202 — Nombre no válido
- **Dado** un usuario con espacios o con eñe
- **Cuando** se envía
- **Entonces** se dice junto al campo qué se admite.

### AC-203 — Se corta al crear
- **Dado** que la conexión se corta después de enviar el formulario
- **Cuando** la web lo nota
- **Entonces** dice que puede haberse creado, y ofrece ir a la lista a mirarlo.

### AC-204 — No se puede copiar
- **Dado** un navegador que no deja copiar
- **Cuando** se pulsa «Copiar»
- **Entonces** se dice, y el texto se puede seleccionar.

### AC-205 — Una imagen que no se abre
- **Dado** un fichero que no es una imagen, o un SVG
- **Cuando** se elige como logo
- **Entonces** se dice qué se admite, y no se envía nada.

### AC-206 — Un logo que ocupa demasiado
- **Dado** que nginx rechaza el logo por pasar de 1 MB
- **Cuando** la web recibe la respuesta
- **Entonces** pide una imagen más sencilla, y sigue el logo que había.

## Privacidad y seguridad

### AC-301 — Quien no debe no llega
- **Dado** una cuenta `user`, o un `owner` en las pantallas del `admin`
- **Cuando** abre el menú o escribe la dirección
- **Entonces** el menú no lo ofrece y la dirección dice que esa página no existe.
- **Y** la API responde 403 aunque se la llame directamente.

### AC-302 — El administrador no ve lo que guarda un taller
- **Dado** un taller con coches, documentos, clientes y cuentas `user`
- **Cuando** el `admin` abre su pantalla
- **Entonces** solo ve su nombre, su estado y sus responsables, y la web no ha pedido nada más.

### AC-303 — La contraseña no queda registrada
- **Dado** un taller y una cuenta recién creados
- **Cuando** se miran los registros del servidor y `audit_log`
- **Entonces** consta quién los creó y cuándo, y no aparece ninguna contraseña.

### AC-304 — Antes de entrar, solo el nombre y el logo
- **Dado** alguien sin sesión en la pantalla de entrada
- **Cuando** se mira lo que ha pedido la web
- **Entonces** solo ha pedido el nombre y las imágenes del logo, y nada de eso dice de qué taller ni de
  qué cuenta es.
- **Y** «Nombre y logo» solo se le ofrece al `admin`. A los demás, la dirección dice que esa página no
  existe.

## Accesibilidad

### AC-401 — Revisión automática
- **Dado** cada pantalla nueva, en claro y en oscuro
- **Cuando** se pasa la revisión
- **Entonces** no hay ningún fallo de nivel AA.

### AC-402 — Solo con el teclado y con un lector de pantalla
- **Dado** el formulario de crear un taller
- **Cuando** se completa sin ratón
- **Entonces** al terminar, el teclado pasa a la invitación y se anuncia que el taller está creado.

### AC-403 — El logo no estorba
- **Dado** un logo puesto
- **Cuando** se recorren la pantalla de entrada y la cabecera con un lector de pantalla
- **Entonces** el logo no se anuncia, y el nombre se lee una sola vez.

## Degradación

### AC-501 — Sin IA y sin internet
- **Dado** `LLM_ENABLED=false` y un servidor sin salida a internet
- **Cuando** se usan estas pantallas
- **Entonces** funcionan igual.

## Trazabilidad

| Regla | Criterios |
|---|---|
| `ADM-R001` | AC-001, AC-102, AC-303 |
| `ADM-R002` | AC-002, AC-103, AC-204 |
| `ADM-R003` | AC-302 |
| `ADM-R004` | AC-004, AC-005, AC-008 |
| `ADM-R005` | AC-010 |
| `ADM-R006` | AC-013, AC-107, AC-108 |
| `IDN-R002` | AC-201 |
| `IDN-R003` | AC-001, AC-006, AC-007 |
| `IDN-R005` a `IDN-R008` | AC-001, AC-004, AC-005, AC-006, AC-008 |
| `IDN-R013` | AC-303 |
| `IDN-R017` | AC-010, AC-011, AC-012, AC-304 |
| `IDN-R018` | AC-010, AC-304 |
| `IDN-R019` | AC-011, AC-109, AC-205, AC-206 |
| `WEB-R001` | AC-104, AC-301, AC-304 |
| `WEB-R005` y `WEB-R006` | AC-201, AC-202, AC-203, AC-204, AC-205, AC-206 |
| `WEB-R008` | AC-106, AC-110, AC-401, AC-402, AC-403 |
| `WEB-R009` | AC-004, AC-005, AC-008 |
| `WKS-R005` | AC-302 |

AC-003, AC-009, AC-012, AC-013, AC-101, AC-105 y AC-501 comprueban las pantallas de la especificación.
