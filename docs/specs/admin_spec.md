# Spec — `admin`

- **Contexto:** ninguno. Son pantallas de `frontend/`, y usan la API de los demás módulos.
- **Épica:** `E11`
- **Estado:** aprobada
- **ADRs relacionados:** 0012, 0016, 0017, 0021, 0022, 0026, 0027, 0028

## Propósito

Que quien administra cree talleres y dé acceso a sus responsables desde la web, sin entrar en el
servidor. Y que cada responsable lleve las cuentas de su taller sin pedírselas a nadie.

## Alcance

Se entrega por partes. Aquí se detallan la primera y la tercera. Las copias de la cuarta, en
[`ops_spec.md`](ops_spec.md). El estado del sistema y el registro de la quinta, en
[`system_spec.md`](system_spec.md).

| Parte | Qué lleva | API |
|---|---|---|
| 1 | Talleres, sus responsables y las cuentas de cada taller. El manual de administración | Está hecha |
| 2 | Lo común a todos los talleres: categorías, modelos y tamaño máximo de un documento | Está hecha |
| 3 | El nombre de la aplicación y su logo (ADR-0026). Sin el suyo, el de Open Garage (ADR-0027) | Está hecha |
| 4 | Las copias de seguridad, en [`ops_spec.md`](ops_spec.md) | Está hecha: se ven, se hacen, se restauran, se exportan, se importan y se guardan fuera del servidor (ADR-0025) |
| 5 | El estado del sistema y el registro de administración, en [`system_spec.md`](system_spec.md) (ADR-0028) | Especificada. Hechos en el servidor el estado del sistema y el registro, y en la web la pantalla del estado y el aviso del inicio. Falta la pantalla del registro y el manual |

## Fuera de alcance

- Crear o recuperar cuentas `admin`: solo con los comandos del servidor (`IDN-R004`).
- Que el `admin` añada responsables a un taller en marcha (`IDN-R003`).
- Pasar una cuenta, un coche o un documento de un taller a otro (`IDN-R001`).
- Borrar talleres o cuentas: se desactivan (`IDN-R008`).
- Enviar correos o mensajes desde el servidor.
- Ver desde la web lo que `audit_log` anota de dentro de los talleres: el registro de administración
  enseña solo una lista cerrada (`SYS-R008`).

## Quién ve cada cosa

| Pantalla | `user` | `owner` | `admin` |
|---|---|---|---|
| Las cuentas de tu taller | No | Sí | Sí, las del suyo |
| Administración, con los talleres | No | No | Sí |
| Manual de administración | No | No | Sí |
| Nombre y logo, para cambiarlos | No | No | Sí |
| Estado del sistema, y su aviso en el inicio | No | No | Sí |
| Registro de administración | No | No | Sí |

El nombre y el logo los ve todo el mundo, también antes de entrar (ADR-0026).

A quien no le toca, el menú no se lo ofrece. Si escribe la dirección, la respuesta es la de una página
que no existe.

## Reglas

| ID | Regla |
|---|---|
| `ADM-R001` | Una contraseña temporal se enseña una sola vez, al crearla. La web no la guarda, no la pone en la dirección y la olvida al salir de esa pantalla. |
| `ADM-R002` | La web prepara la invitación, pero no la envía. Quién la recibe, y por dónde, lo elige la persona. |
| `ADM-R003` | La pantalla de un taller enseña su nombre, su estado y sus responsables. Nunca cuántos coches, documentos o clientes tiene, ni quiénes son sus demás cuentas (`WKS-R005`). |
| `ADM-R004` | Antes de desactivar algo o de restablecer una contraseña se pregunta, y la pregunta dice a quién echa en ese momento. |
| `ADM-R005` | La web dice el nombre que haya puesto el `admin` donde antes decía «Open Garage»: en la pestaña, en la pantalla de entrada y en la invitación. Los manuales siguen diciendo «Open Garage», porque cuentan cómo funciona el programa, y llevan su logo en la portada (ADR-0027). |
| `ADM-R006` | La web pide el nombre y el logo al abrirse, también antes de entrar, y los recuerda en ese dispositivo. Mientras llegan, usa los que recuerda. Si nunca los ha visto y no llegan, dice «Open Garage», con su logo. |

## Pantallas

### El menú

- El responsable ve además «Cuentas de tu taller».
- El `admin`, también «Administración».

### Administración

- Una lista con lo que se puede administrar. En esta parte, «Talleres» y «Manual de administración». Las
  siguientes añaden lo suyo. Lo que aún no existe no sale.

### Talleres

- La lista, por nombre, con «Ver más». Un taller desactivado lo dice. Abajo, «Crear taller».
- **Crear un taller** pide su nombre y el usuario de su primer responsable. Al terminar enseña la
  invitación.
- **La pantalla de un taller** enseña su nombre, desde cuándo existe, si está activo y sus responsables.
  Desde ella se le cambia el nombre, se desactiva y se reactiva.
- **Restablecer la contraseña** de un responsable enseña una invitación nueva. Es para quien la ha
  olvidado y no tiene en su taller otro responsable que se la cambie. Solo se ofrece si la cuenta y el
  taller están activos: si no, la invitación no serviría para entrar.
- El `admin` no puede desactivar su propio taller: no se le ofrece.

### Las cuentas de tu taller

- La lista, por nombre de usuario, con «Ver más». Cada una dice si es responsable, si está desactivada y
  si aún no ha cambiado la contraseña temporal. La propia dice «Tú», y una `admin`, que lo es.
- **Añadir cuenta** pide el usuario y si será responsable, y explica qué puede hacer quien lo es. Avisa de
  que después no se puede cambiar: la API no lo permite. Al terminar enseña la invitación.
- En cada cuenta: restablecer la contraseña, y desactivarla o reactivarla. No en la propia, que cambia su
  contraseña desde el menú, ni en una `admin`. Restablecerla solo se ofrece si la cuenta está activa.
- Reactivar no pregunta: no echa a nadie.

### La invitación

- Lleva el nombre de la aplicación (`ADM-R005`), la dirección de la web, el usuario, la contraseña
  temporal y hasta cuándo vale:

  ```
  Open Garage
  https://taller.ejemplo
  Usuario: paco
  Contraseña temporal: k7mf-q2xr-9hdt-w4pb
  Vale hasta el 2 de enero, a las 10:05. Al entrar, te pedirá elegir la tuya.
  ```

- «Copiar» la deja lista para pegar. Si el dispositivo tiene un menú de compartir, como los móviles,
  «Enviar» lo abre. Si el navegador no permite ninguna de las dos, el texto se puede seleccionar.
- La dirección es la que está usando quien invita. Si es la del propio equipo, como `localhost`, a los
  demás no les sirve: no se pone, y se avisa de que hay que añadirla.
- Avisa de que no se volverá a ver. Si se pierde, se restablece y sale otra.

### El manual de administración

- En PDF, igual que el de uso, y aparte de él: cómo se instala, se abre a la red y se actualiza el
  servidor, y cómo se crean los talleres.
- Se abre desde «Administración», en otra pestaña. No lleva direcciones, claves ni nombres de ninguna
  instalación.
- Sus órdenes se copian del PDF tal cual: cada una cabe en su línea.
- Solo cuenta lo que ya se puede hacer. Las copias de seguridad se ven, se hacen, se restauran, se
  exportan y se importan desde la web (parte 4). Cuenta también cómo guardar la clave de cifrado fuera del
  servidor, cómo abrir lo exportado sin la aplicación (AC-007 de ops) y, para cambiar de versión o de
  equipo, cómo copiar a mano la carpeta de los datos. Lo previsto va en el último capítulo.
- Abrir la web a la red local es una orden, `scripts/abrir-red-local.sh`. Qué hace está en
  [`cimientos_acceptance_tests.md`](cimientos_acceptance_tests.md), AC-403.
- Con la parte 3, cuenta también cómo cambiar el nombre y el logo, y que se ven sin entrar.

### Nombre y logo

Es la parte 3. Se llega desde «Administración», en «Nombre y logo».

- Arriba avisa: lo que se pone aquí lo ve cualquiera que abra la dirección, también sin entrar.
- **El nombre.** Un campo con el actual y «Guardar». Dice dónde sale: en la pestaña, en la pantalla de
  entrada y en las invitaciones.
- **El logo.** Se ve como queda en la pantalla de entrada y como icono. Sin logo propio, es el de Open
  Garage, con «Poner otro logo». Con uno propio, «Cambiar logo» y «Volver al de Open Garage»
  (ADR-0027).
- Poner o cambiar el logo abre el selector de ficheros: PNG, JPG o WebP. También vale una foto del móvil.
  La web lo reduce, como mucho a 512 px de lado y sin agrandarlo, y lo envía en PNG, con su
  transparencia (`IDN-R019`).
- «Volver al de Open Garage» pregunta antes, y dice que la entrada, la cabecera y la pestaña vuelven a
  él. Borra el logo propio.
- Al guardar, la pestaña, la cabecera y el icono cambian en el acto. Quien ya tenga la web abierta lo
  verá al volver a abrirla.

### Dónde se ven el nombre y el logo

- **La pantalla de entrada:** el logo, grande, encima del nombre. También mientras carga y mientras se
  restaura una copia, que dicen el nombre igual que ella.
- **La cabecera** de cada pantalla: el logo, pequeño, delante del título, después de «Volver» si lo hay.
  En el inicio, el título es el nombre del taller. No crece con la letra, para dejar sitio al título:
  como mucho 32 px de alto y 96 px de ancho, con su forma. El visor de documentos, que ocupa la
  pantalla entera, no lo lleva.
- **La pestaña:** el nombre en su título, y el icono del logo.
- **La invitación:** su primera línea es el nombre.
- Sin logo propio, en todos esos sitios sale el de Open Garage, que lleva la web (ADR-0027). Su icono
  es también el del móvil al instalarla, y la web lo guarda para abrirse sin conexión.
- Un lector de pantalla no anuncia el logo: lo que dice ya está escrito, en el título o al lado.
- `index.html` no escribe ningún nombre: la web lo pone en cuanto lo sabe. El manifiesto sigue diciendo
  «Open Garage», con su icono, hasta la E12, que los cambiará por estos.

El manual de uso gana un capítulo, «Las cuentas de tu taller», para quien es responsable (`DOCS-R003`).

## Validaciones

Las de [`identity`](identity_spec.md). La web solo comprueba antes de enviar que lo obligatorio no está
vacío, y que el logo elegido se puede abrir como imagen.

## Errores esperados

El mensaje del servidor, junto a su campo (`WEB-R005`). Los que pone la web:

| Cuándo | Qué ve el usuario |
|---|---|
| Se corta la conexión justo al crear un taller o una cuenta | «No se sabe si ha llegado a crearse. Míralo en la lista antes de repetirlo; si está, restablece su contraseña», con un enlace a la lista |
| No se ha podido copiar | «No se ha podido copiar. Selecciona el texto y cópialo tú» |
| No se ha podido enviar | «No se ha podido enviar. Copia el texto y pásaselo tú» |
| El navegador no puede abrir la imagen elegida, o es un SVG | «No se ha podido abrir la imagen. Prueba con un PNG, un JPG o un WebP» |
| nginx rechaza el logo por pasar de 1 MB, sin el formato de la API | «El logo ocupa demasiado. Prueba con una imagen más sencilla» |

## Dependencias

- Usa la API de `identity`. Le añade una ruta: consultar un taller, para que su pantalla se pueda abrir
  directamente. Está en [`identity_contracts.md`](identity_contracts.md).
- La parte 3 usa las rutas del nombre y el logo, también de `identity` (ADR-0026).
- No necesita ninguna librería ni ningún trabajo en cola. La parte 3 reduce el logo en el navegador,
  como la foto de portada, y su tabla es de `identity`.

## Orden de construcción

De la parte 1:

1. Talleres, con su responsable y la invitación. **Hecho.**
2. Las cuentas de tu taller, y su capítulo en el manual de uso. **Hecho.**
3. El manual de administración, y la orden que abre la web a la red local. **Hecho.**

De la parte 3:

1. La especificación y ADR-0026. **Hecho.**
2. El servidor: la tabla, las rutas y el logo. **Hecho.**
3. La web, en tres piezas:
   1. El nombre y el logo en todas las pantallas, recordados en el dispositivo. **Hecho.**
   2. La pantalla «Nombre y logo», que los cambia, y la reducción del logo en el navegador. **Hecho.**
   3. El logo de Open Garage cuando no hay otro, sus iconos y «Volver al de Open Garage» (ADR-0027).
      **Hecho.**
4. Su apartado en el manual de administración, y el logo de Open Garage en la portada de los dos
   manuales. **Hecho.**

## Pendiente para las demás partes

- **Parte 2.** Borrar una categoría o un modelo pide elegir a cuál pasa lo que tenía (`TAX-R002`,
  `VEH-R007`). El `admin` no ve de quién es.
- **Parte 3.** Con un logo propio, el icono para instalar la aplicación en un móvil saldrá de su icono
  cuadrado, en la E12. Hasta entonces es el de Open Garage.
- **Parte 4.** Las copias están en [`ops_spec.md`](ops_spec.md) (ADR-0024). Restaurar una copia lo hace
  siempre una persona, nunca la aplicación por su cuenta.
- **Parte 5.** El estado del sistema y el registro de administración están en
  [`system_spec.md`](system_spec.md) (ADR-0028), con su orden de construcción.

## Preguntas abiertas

- Ninguna.
