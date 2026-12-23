# Spec — `customers`

- **Contexto:** `customers`
- **Épica:** `E18`
- **Estado:** aprobada
- **ADRs relacionados:** 0012, 0013

## Propósito

Saber de quién es cada coche y cómo localizar a esa persona, guardando de ella lo mínimo.

«Cliente» incluye aquí a los amigos y a la familia: los talleres son de aficionados.

## Alcance

- Dar de alta, consultar y modificar los clientes del propio taller.
- Borrar un cliente para siempre.
- Decir de qué cliente es un coche, cambiarlo o quitarlo, y ver los coches de cada uno.
- Eliminar para siempre un coche archivado, que quedó pendiente en E4.

Lo relativo al coche se detalla en los documentos de [`vehicles`](vehicles_spec.md).

## Fuera de alcance

- Pantallas: empiezan en E8. Hasta entonces se prueba desde `/api/docs`, en desarrollo.
- Más campos en la ficha, como correo, dirección o DNI. Cada uno exige un ADR (`CUS-R001`).
- Varios clientes por coche, y el historial de dueños anteriores.
- Que los clientes entren en la aplicación (`CUS-R004`) o reciban avisos.
- Vincular documentos a un cliente. Se vinculan a sus coches (E5).

## Entidades y ciclo de vida

| Entidad | Descripción | De quién es | Estados |
|---|---|---|---|
| `Customer` | Una persona que lleva algún coche al taller | Privado del taller | Existe o se borra |

No hay clientes archivados. Si un cliente ya no interesa, sus datos sobran.

## Quién puede hacer qué

| Acción | `user` | `owner` | `admin` |
|---|---|---|---|
| Consultar, crear y modificar los clientes de su taller | Sí | Sí | Sí |
| Decir de qué cliente es un coche de su taller | Sí | Sí | Sí |
| Borrar un cliente de su taller | No | Sí | Sí |
| Ver o tocar los clientes de otro taller | No | No | No |

El `admin` hace de responsable, pero solo en su propio taller.

## Reglas de negocio

| ID | Regla |
|---|---|
| `CUS-R001` | La ficha de cliente tiene una lista cerrada de campos: nombre o alias (obligatorio), teléfono y notas. Añadir uno exige un ADR. |
| `CUS-R002` | Un coche tiene como mucho un cliente, y puede no tener ninguno. |
| `CUS-R003` | Cliente y coche vinculados pertenecen siempre al mismo taller. |
| `CUS-R004` | Los clientes no tienen acceso a la aplicación. |
| `CUS-R005` | Cualquier cuenta del taller crea y modifica clientes. Solo el responsable los borra. |
| `CUS-R006` | Al borrar un cliente, sus coches se quedan en el taller, sin cliente. |

Aclaraciones:

- **`CUS-R002`.** Un cliente puede tener muchos coches, o ninguno. Un coche archivado conserva
  el suyo.
- **`CUS-R005`.** Borrar no tiene vuelta atrás, por eso lo hace el responsable. Vaciar el
  teléfono o las notas es modificar, y lo puede hacer cualquiera.
- **`CUS-R006`.** También los archivados. El coche conserva la matrícula, el VIN, el alias y las
  notas, que pueden decir de quién era. Si también sobran, se cambian o se elimina el coche
  (`VEH-R008`). La pantalla lo avisará antes de borrar.

`CUS-R005` y `CUS-R006` las decidió el propietario el 2026-12-23. La segunda resuelve lo que
ADR-0013 dejó pendiente.

## Invariantes

- Todo cliente pertenece a un taller y no cambia nunca de taller.
- Ningún coche apunta a un cliente que no existe, ni a uno de otro taller.

## Validaciones

Los textos se guardan sin espacios en los extremos ni repetidos. Las notas conservan sus saltos
de línea. Todo lo que no se cumpla responde `validation_error`.

| Campo | Obligatorio | Regla |
|---|---|---|
| Nombre o alias | Sí | De 1 a 80 caracteres, con alguna letra o número |
| Teléfono | No | De 6 a 15 cifras, con un `+` delante si se quiere. Se admiten espacios, puntos, guiones y paréntesis, pero no se guardan |
| Notas | No | Hasta 2.000 caracteres |

El nombre y el teléfono se pueden repetir: hay padres e hijos que comparten los dos. La
aplicación no avisa.

## Errores esperados

| Código | Cuándo | Qué ve el usuario |
|---|---|---|
| `permission_denied` | Borra un cliente quien no es responsable | «No tienes permiso para esta operación» |
| `not_found` | El cliente no existe o es de otro taller | «No se encontró el cliente» |
| `validation_error` | Teléfono no válido | «El teléfono debe tener entre 6 y 15 cifras» |
| `validation_error` | El cliente elegido para un coche no existe o es de otro taller | «El cliente elegido no existe» |

## Privacidad

- La ficha es privada del taller y no sale a una IA externa (`DATA-R011`). Tampoco aparece en
  los registros, en `audit_log` ni en los mensajes de error (`DATA-R002`).
- No se busca por nombre ni por teléfono en la dirección, igual que con la matrícula. La lista
  va por orden alfabético.
- **Borrar es borrar** (`DATA-R014`). La base de datos sobrescribe la ficha: no basta con dejar
  de mostrarla, porque su texto seguiría en el fichero y en las copias futuras.
- Dos límites que hay que reconocer:
  - Las copias de seguridad anteriores la conservan hasta que se renuevan (ADR-0013).
  - El fichero auxiliar de SQLite (`-wal`) puede conservarla hasta que se recicla, lo que
    depende del uso.
- Las notas son texto libre. La aplicación no puede saber lo que se escribe en ellas.

## Dependencias

- Depende de E2 (`Principal`, `AuditLog` y las rutas protegidas) y de E4 (los coches).
- `vehicles` guarda solo el identificador del cliente. Ninguno de los dos importa al otro
  (`ARCH-R002`): los une `container.py`.
- No emite eventos de dominio. Borrar al cliente y soltar sus coches ocurre en la misma
  transacción, y un evento no lo garantiza.

## Pendiente para otros módulos

- **E5.** Decide qué pasa con los documentos y las anotaciones de un coche que se elimina.
- **Pantallas.** Antes de borrar un cliente, muestran sus coches y avisan de lo que conservan.

## Preguntas abiertas

- Ninguna.
