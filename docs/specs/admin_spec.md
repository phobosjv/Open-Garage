# Spec — `admin`

- **Contexto:** ninguno. Son pantallas de `frontend/`, y usan la API de los demás módulos.
- **Épica:** `E11`
- **Estado:** aprobada
- **ADRs relacionados:** 0012, 0016, 0017, 0021, 0022

## Propósito

Que quien administra cree talleres y dé acceso a sus responsables desde la web, sin entrar en el
servidor. Y que cada responsable lleve las cuentas de su taller sin pedírselas a nadie.

## Alcance

Se entrega por partes. Aquí se detalla la primera; cada una de las demás se detalla antes de su código.

| Parte | Qué lleva | API |
|---|---|---|
| 1 | Talleres, sus responsables y las cuentas de cada taller. El manual de administración | Está hecha, salvo una ruta |
| 2 | Lo común a todos los talleres: categorías, modelos y tamaño máximo de un documento | Está hecha |
| 3 | El nombre de la aplicación y su logo | Falta |
| 4 | Las copias de seguridad, en [`ops_spec.md`](ops_spec.md). Después, el estado del sistema | Hechas las copias: se ven, se hacen, se restauran, se exportan, se importan y se guardan fuera del servidor (ADR-0025). Falta el estado del sistema |

## Fuera de alcance

- Crear o recuperar cuentas `admin`: solo con los comandos del servidor (`IDN-R004`).
- Que el `admin` añada responsables a un taller en marcha (`IDN-R003`).
- Pasar una cuenta, un coche o un documento de un taller a otro (`IDN-R001`).
- Borrar talleres o cuentas: se desactivan (`IDN-R008`).
- Enviar correos o mensajes desde el servidor.
- Consultar `audit_log` desde la web. Se decidirá con el estado del sistema.

## Quién ve cada cosa

| Pantalla | `user` | `owner` | `admin` |
|---|---|---|---|
| Las cuentas de tu taller | No | Sí | Sí, las del suyo |
| Administración, con los talleres | No | No | Sí |
| Manual de administración | No | No | Sí |

A quien no le toca, el menú no se lo ofrece. Si escribe la dirección, la respuesta es la de una página
que no existe.

## Reglas

| ID | Regla |
|---|---|
| `ADM-R001` | Una contraseña temporal se enseña una sola vez, al crearla. La web no la guarda, no la pone en la dirección y la olvida al salir de esa pantalla. |
| `ADM-R002` | La web prepara la invitación, pero no la envía. Quién la recibe, y por dónde, lo elige la persona. |
| `ADM-R003` | La pantalla de un taller enseña su nombre, su estado y sus responsables. Nunca cuántos coches, documentos o clientes tiene, ni quiénes son sus demás cuentas (`WKS-R005`). |
| `ADM-R004` | Antes de desactivar algo o de restablecer una contraseña se pregunta, y la pregunta dice a quién echa en ese momento. |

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

- Lleva la dirección de la web, el usuario, la contraseña temporal y hasta cuándo vale:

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

El manual de uso gana un capítulo, «Las cuentas de tu taller», para quien es responsable (`DOCS-R003`).

## Validaciones

Las de [`identity`](identity_spec.md). La web solo comprueba antes de enviar que lo obligatorio no está
vacío.

## Errores esperados

El mensaje del servidor, junto a su campo (`WEB-R005`). Los que pone la web:

| Cuándo | Qué ve el usuario |
|---|---|
| Se corta la conexión justo al crear un taller o una cuenta | «No se sabe si ha llegado a crearse. Míralo en la lista antes de repetirlo; si está, restablece su contraseña», con un enlace a la lista |
| No se ha podido copiar | «No se ha podido copiar. Selecciona el texto y cópialo tú» |
| No se ha podido enviar | «No se ha podido enviar. Copia el texto y pásaselo tú» |

## Dependencias

- Usa la API de `identity`. Le añade una ruta: consultar un taller, para que su pantalla se pueda abrir
  directamente. Está en [`identity_contracts.md`](identity_contracts.md).
- No necesita ninguna librería, ninguna tabla ni ningún trabajo en cola.

## Orden de construcción

De la parte 1:

1. Talleres, con su responsable y la invitación. **Hecho.**
2. Las cuentas de tu taller, y su capítulo en el manual de uso. **Hecho.**
3. El manual de administración, y la orden que abre la web a la red local. **Hecho.**

## Pendiente para las demás partes

- **Parte 2.** Borrar una categoría o un modelo pide elegir a cuál pasa lo que tenía (`TAX-R002`,
  `VEH-R007`). El `admin` no ve de quién es.
- **Parte 3.** El nombre y el logo se ven antes de entrar. Habrá que decidir qué formatos se admiten y qué
  icono sale al instalar la aplicación en un móvil (E12).
- **Parte 4.** Las copias están en [`ops_spec.md`](ops_spec.md) (ADR-0024). Restaurar una copia lo hace
  siempre una persona, nunca la aplicación por su cuenta. Falta el estado del sistema: el espacio, la cola
  y los servicios en marcha.

## Preguntas abiertas

- Ninguna.
