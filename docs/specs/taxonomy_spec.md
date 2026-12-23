# Spec — `taxonomy`

- **Contexto:** `taxonomy`
- **Épica:** `E3`
- **Estado:** aprobada
- **ADRs relacionados:** 0010, 0012, 0014

## Propósito

Un árbol de categorías común a todos los talleres. Todo documento va en una categoría
(`DOC-R001`), así que este módulo tiene que existir antes de subir el primero.

## Alcance

- Consultar el árbol.
- Crear, renombrar, mover y borrar categorías.
- Árbol de partida: 10 categorías principales y 42 subcategorías.
- Registro de cada cambio en `audit_log`.

## Fuera de alcance

- Pantallas: empiezan en E8. Hasta entonces se prueba desde `/api/docs`, en desarrollo.
- Asignar una categoría a un documento: es de [`documents`](documents_spec.md).
- Buscar y explorar por categoría (E8 y E9).
- El tipo de documento (manual, esquema, factura, foto). Es otro dato, de `documents`: una factura de
  frenos va en «Frenos».
- Categorías propias de un taller, y un documento en varias categorías a la vez (ADR-0010).

## Entidades y ciclo de vida

| Entidad | Descripción | Estados |
|---|---|---|
| `Category` | Un sitio del árbol donde clasificar documentos | Existe o se borra. No hay categorías desactivadas |

Una categoría sin otra por encima es **principal**. Las diez de partida son además **del
sistema**.

## Quién puede hacer qué

| Acción | `user` | `owner` | `admin` |
|---|---|---|---|
| Consultar el árbol | Sí | Sí | Sí |
| Crear, renombrar, mover y borrar categorías | No | No | Sí |

## Reglas de negocio

| ID | Regla |
|---|---|
| `TAX-R001` | Las categorías del sistema no se borran; se pueden renombrar y se les pueden colgar hijas. |
| `TAX-R002` | Borrar una categoría con documentos exige reasignarlos primero. |
| `TAX-R003` | El árbol es común a todos los talleres. Lo consulta cualquier cuenta y solo lo modifica el `admin`. |
| `TAX-R004` | Dos categorías que cuelgan del mismo sitio no pueden llamarse igual. No cuentan las mayúsculas, las tildes ni los signos. |
| `TAX-R005` | El árbol tiene tres niveles como máximo. |
| `TAX-R006` | Una categoría se mueve con todas sus subcategorías, y nunca dentro de sí misma. Las del sistema no se mueven. |
| `TAX-R007` | Solo se borra una categoría vacía, sin subcategorías ni documentos. El borrado es definitivo. |

`TAX-R001` y `TAX-R002` vienen del ADR-0010.

Cuatro motivos que no son evidentes:

- **`TAX-R002`.** El `admin` elige otra categoría y pasan a ella todos los documentos, también los
  privados de otros talleres y los que están en una papelera. Se le dice que los hay, pero no
  cuáles, cuántos ni de quién (`WKS-R005`).
- **`TAX-R003`.** El requisito original era poder crear una categoría al subir un documento.
  Entonces había un solo taller. Ahora la vería todo el mundo, así que solo podrá hacerlo el
  `admin` (decisión del propietario, 2026-12-22). Los demás eligen entre las que hay, con
  «Documentación general» como recurso. Además evita que el nombre de un cliente acabe en
  una categoría (`DATA-R013`).
- **`TAX-R005`.** En el móvil, con más niveles hay que buscar en vez de elegir. Ampliar el
  límite más adelante es fácil; reducirlo, no.
- **`TAX-R006`.** `TAX-R001` enumera lo que admiten las del sistema: renombrarlas y colgarles
  hijas. Moverlas no está en la lista. Así el primer nivel conserva siempre las diez.

## Excepciones a reglas existentes

| Regla | Excepción | Motivo |
|---|---|---|
| `DATA-R005` | Una categoría se borra de forma definitiva, sin papelera | Solo se borra vacía: no se pierde ningún documento, y volver a crearla cuesta lo mismo que recuperarla |

## Invariantes

- Toda categoría es principal o cuelga de una que existe.
- Ninguna categoría cuelga de sí misma, ni directamente ni a través de otras.
- Las diez del sistema existen siempre y están en el primer nivel.

## Validaciones

| Campo | Regla | Error |
|---|---|---|
| Nombre | De 1 a 60 caracteres, con alguna letra o número. Se quitan los espacios de los extremos y los repetidos | `validation_error` |
| Nombre | Distinto de los que ya cuelgan del mismo sitio (`TAX-R004`) | `conflict` |
| Categoría superior | Existe, no es ella misma ni una de sus subcategorías, y no se superan los tres niveles | `validation_error` |

## Errores esperados

| Código | Cuándo | Qué ve el usuario |
|---|---|---|
| `permission_denied` | Cambia algo quien no es `admin` | «No tienes permiso para esta operación» |
| `not_found` | La categoría no existe | «No se encontró la categoría» |
| `conflict` | Nombre repetido en el mismo sitio | «Ya hay una categoría con ese nombre en ese lugar» |
| `conflict` | Mover o borrar una del sistema | «Las categorías del sistema se pueden renombrar, pero no mover ni borrar» |
| `conflict` | Borrar una que tiene subcategorías | «Antes de borrarla, mueve o borra sus subcategorías» |
| `conflict` | Borrar una con documentos sin elegir otra | «Hay documentos en esta categoría. Elige otra para ellos antes de borrarla» |
| `validation_error` | La elegida es la misma que se borra | «Elige una categoría distinta de la que vas a borrar» |
| `validation_error` | La elegida no existe | «La categoría elegida no existe» |
| `validation_error` | Nombre no válido | «El nombre debe tener entre 1 y 60 caracteres, con alguna letra o número» |
| `validation_error` | La categoría superior no existe | «La categoría de destino no existe» |
| `validation_error` | Moverla dentro de sí misma | «Una categoría no puede ir dentro de sí misma» |
| `validation_error` | Se superan los tres niveles | «No puede haber más de tres niveles de categorías» |

## Árbol de partida

Las diez principales son las del ADR-0010 y son del sistema. Las subcategorías las aceptó el
propietario el 2026-12-22 como punto de partida: el `admin` puede renombrarlas, moverlas y
borrarlas.

| Principal | Subcategorías |
|---|---|
| Motor | Bloque y culata · Distribución · Lubricación · Refrigeración · Alimentación e inyección · Turbo y admisión · Escape y emisiones |
| Transmisión y embrague | Embrague · Caja de cambios manual · Caja de cambios automática · Diferencial y palieres · Cadena, correa y cardán |
| Frenos | Discos y pastillas · Tambores y zapatas · Circuito hidráulico · Freno de estacionamiento · ABS y control de estabilidad |
| Suspensión y dirección | Amortiguadores y muelles · Horquilla · Brazos y rótulas · Dirección · Ruedas y neumáticos |
| Sistema eléctrico y electrónica | Esquemas eléctricos · Encendido · Iluminación · Batería, carga y arranque · Centralitas y sensores · Cuadro de instrumentos |
| Carrocería y chasis | Puertas, lunas y cerraduras · Interior y asientos · Pintura y corrosión · Airbag y cinturones |
| Climatización | Aire acondicionado · Calefacción y ventilación |
| Diagnosis y códigos OBD2 | Códigos de avería · Guías de diagnosis |
| Mantenimiento y revisiones | Planes de mantenimiento · Pares de apriete · Aceites, líquidos y capacidades |
| Documentación general | Manuales de taller · Manuales de usuario · Fichas técnicas |

Se muestra por orden alfabético, y cada categoría seguida de sus subcategorías.

## Dependencias

- Depende de E2: `Principal`, `AuditLog` y las rutas protegidas.
- Entrega el árbol a E5, E8 y E9. Cada documento irá en una categoría, del nivel que sea, y
  filtrar por una incluirá sus subcategorías.
- No emite eventos de dominio.

## Preguntas abiertas

- Ninguna.
