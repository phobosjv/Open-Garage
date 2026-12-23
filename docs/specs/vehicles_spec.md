# Spec — `vehicles`

- **Contexto:** `vehicles`
- **Épica:** `E4`
- **Estado:** aprobada
- **ADRs relacionados:** 0012, 0013

## Propósito

Saber de qué vehículo se habla. Los **modelos** son comunes y servirán para clasificar la
documentación técnica. Los **coches** son los de cada taller, y solo los ve ese taller.

«Coche» incluye aquí motos y furgonetas.

## Alcance

- Consultar, buscar y crear modelos. Corregirlos y borrarlos, solo el `admin`.
- Consultar las marcas que ya existen, para no escribir la misma de dos formas.
- Dar de alta, consultar, modificar, archivar y recuperar los coches del propio taller.
- Lista de partida con marcas y modelos habituales.

## Fuera de alcance

- Pantallas: empiezan en E8. Hasta entonces se prueba desde `/api/docs`, en desarrollo.
- Asociar un coche a un cliente (E18) y un documento a un modelo o a un coche (E5).
- Eliminar un coche para siempre. Se decide en E18, junto con el borrado de clientes.
- Obtener los datos a partir del VIN: es de `sources`.
- Historial de kilómetros e intervenciones (Fase 2).

## Entidades y ciclo de vida

| Entidad | Descripción | De quién es | Estados |
|---|---|---|---|
| `VehicleModel` | Un modelo con un motor concreto: «SEAT Ibiza, 1999-2002, diésel, 1.896 cc, 90 CV» | Común | Existe o se borra |
| `VehicleUnit` | Un coche concreto | Privado del taller | Activo o archivado |

Un mismo coche con dos motores son dos modelos, porque su documentación es distinta. Un
documento que sirva para ambos se vinculará a los dos (`DOC-R002`).

## Quién puede hacer qué

| Acción | `user` | `owner` | `admin` |
|---|---|---|---|
| Consultar y crear modelos | Sí | Sí | Sí |
| Corregir y borrar modelos | No | No | Sí |
| Todo lo relativo a los coches de su taller | Sí | Sí | Sí |
| Ver o tocar los coches de otro taller | No | No | No |

## Reglas de negocio

| ID | Regla |
|---|---|
| `VEH-R001` | Un `VehicleUnit` siempre pertenece a un `VehicleModel`. |
| `VEH-R002` | El VIN es opcional; si se informa, es único dentro del taller y se valida (17 caracteres, sin I/O/Q). |
| `VEH-R003` | Un `VehicleModel` se identifica por marca + modelo + rango de años + motorización (cilindrada y potencia, o `engine_code` si se conoce). |
| `VEH-R004` | La matrícula es opcional y privada del taller. |
| `VEH-R005` | Los modelos son comunes a todos los talleres. Cualquier cuenta los consulta y los crea; solo el `admin` los corrige y los borra. |
| `VEH-R006` | No hay dos modelos iguales, ni una marca escrita de dos formas. No cuentan las mayúsculas, las tildes, los espacios ni los signos, salvo el `+`. |
| `VEH-R007` | Un modelo con coches solo se borra si se elige otro para ellos. El borrado es definitivo. |
| `VEH-R008` | Un coche no se borra: se archiva, conserva sus datos y se puede recuperar. |

Aclaraciones:

- **`VEH-R003`.** El combustible forma parte de la motorización. Sin él, un gasolina y un
  diésel con la misma cilindrada y potencia serían el mismo modelo. Un eléctrico no tiene
  cilindrada: le basta la potencia.
- **`VEH-R002`.** Un coche archivado conserva su VIN, así que no se puede dar de alta otro con
  el mismo. El aviso dice que está archivado, para que se recupere. El VIN de 17 caracteres se
  generalizó hacia 1981: un número de bastidor más corto se apunta en las notas.
- **`VEH-R004`.** Se admite la misma matrícula en dos coches. Solo el VIN identifica a uno.
- **`VEH-R006`.** «CX-5», «CX 5» y «cx5» son el mismo nombre. El `+` cuenta porque distingue
  modelos reales: el Peugeot 206+ no es el 206. Las marcas distintas para lo mismo, como «VW» y
  «Volkswagen», no se detectan: por eso se ofrecen las que ya existen.
- **`VEH-R007`.** Como cualquiera crea modelos, habrá repetidos con algún dato distinto. Así el
  `admin` puede unirlos. Se le dice que hay coches que usan el modelo, pero no cuáles, cuántos
  ni de quién (`WKS-R005`).

## Excepciones a reglas existentes

| Regla | Excepción | Motivo |
|---|---|---|
| `DATA-R005` | Un modelo se borra de forma definitiva, sin papelera (`VEH-R007`) | Son datos públicos, ningún coche se queda sin modelo y volver a crearlo cuesta lo mismo que recuperarlo |

## Invariantes

- Todo coche pertenece a un taller y tiene un modelo que existe.
- Un coche no cambia nunca de taller.
- Dentro de un taller no hay dos coches con el mismo VIN, tampoco archivados.

## Validaciones

Los textos se guardan sin espacios en los extremos ni repetidos. Las notas conservan sus saltos
de línea. Todo lo que no se cumpla responde `validation_error`.

**Modelo**

| Campo | Obligatorio | Regla |
|---|---|---|
| Tipo | Sí | Turismo, moto o furgoneta |
| Marca | Sí | De 1 a 40 caracteres, con alguna letra o número |
| Nombre | Sí | De 1 a 60 caracteres, con alguna letra o número |
| Primer año | Sí | De 1950 al año que viene |
| Último año | No | Entre el primer año y el que viene. Vacío: se sigue fabricando, o no se sabe |
| Combustible | Sí | Gasolina, diésel, híbrido, eléctrico u otro |
| Cilindrada | Según el caso | De 20 a 10.000 cc. Un eléctrico no la admite |
| Potencia | Según el caso | De 1 a 2.000 CV |
| Código de motor | Según el caso | De 1 a 20 caracteres, con alguna letra o número. Se guarda en mayúsculas |

«Según el caso»: hace falta el código de motor, o bien la cilindrada y la potencia. En un
eléctrico, el código o la potencia.

**Coche**

| Campo | Obligatorio | Regla |
|---|---|---|
| Alias | Sí | De 1 a 60 caracteres. Se puede repetir |
| Modelo | Sí | Existe |
| Matrícula | No | De 1 a 15 letras o números. Se guarda en mayúsculas, sin espacios ni guiones |
| VIN | No | 17 letras o números, sin I, O ni Q. Se guarda en mayúsculas, sin espacios ni guiones |
| Año | No | De 1950 al año que viene. No tiene que caer dentro de los del modelo: un coche se puede matricular más tarde |
| Kilómetros | No | De 0 a 9.999.999. Pueden bajar, para corregir un error |
| Color | No | De 1 a 40 caracteres |
| Notas | No | Hasta 2.000 caracteres |

No se comprueba el dígito de control del VIN: en Europa no es obligatorio, y se rechazarían
números correctos.

## Errores esperados

| Código | Cuándo | Qué ve el usuario |
|---|---|---|
| `permission_denied` | Corrige o borra un modelo quien no es `admin` | «No tienes permiso para esta operación» |
| `not_found` | El modelo no existe | «No se encontró el modelo» |
| `not_found` | El coche no existe o es de otro taller | «No se encontró el coche» |
| `conflict` | Modelo repetido | «Ese modelo ya existe» |
| `conflict` | Borrar un modelo con coches sin elegir otro | «Hay coches de este modelo. Elige otro para ellos antes de borrarlo» |
| `conflict` | VIN de un coche activo del taller | «Ya tienes un coche con ese VIN» |
| `conflict` | VIN de un coche archivado del taller | «Ya tienes un coche con ese VIN, pero está archivado» |
| `validation_error` | Falta la motorización | «Indica el código de motor, o la cilindrada y la potencia» |
| `validation_error` | Falta la motorización de un eléctrico | «Indica el código de motor o la potencia» |
| `validation_error` | Eléctrico con cilindrada | «Un vehículo eléctrico no tiene cilindrada» |
| `validation_error` | Años al revés | «El último año no puede ser anterior al primero» |
| `validation_error` | VIN no válido | «El VIN debe tener 17 letras o números, sin I, O ni Q» |
| `validation_error` | El modelo elegido no existe | «El modelo elegido no existe» |

## Privacidad

- Alias, matrícula, VIN y notas son privados del taller y no salen a una IA externa
  (`DATA-R011`). Tampoco aparecen en los registros, en `audit_log` ni en los mensajes de error.
- Un modelo lo ven todos los talleres: no debe contener datos de un cliente ni de un coche
  concreto (`DATA-R013`). La aplicación no puede comprobarlo. La pantalla lo avisará.
- Las notas del coche tampoco son sitio para datos de clientes: van en su ficha (E18).

## Lista de partida

Marcas y modelos habituales en España desde 1980, con turismos, motos y furgonetas. Es el
**último incremento** de este módulo, y todo lo demás funciona sin ella.

- Cada fila es un modelo con su motor. Son 3.069, de 785 generaciones y 51 marcas.
- Años, cilindrada y potencia salen de fuentes públicas que permiten reutilizarlos, y quedan
  anotadas en [gobierno del dato](../governance/data_governance.md). Lo que no se pudo
  comprobar no entró.
- **Los años son los de la generación**, no los de cada motor.
- En los híbridos, la potencia es la del motor de gasolina, no la total.
- Ninguna fila lleva código de motor: no había dónde comprobarlo.
- El propietario aprobó la lista el 2026-12-22. Se elaboró de forma automática y las filas no se
  han revisado una a una: puede quedar algún motor asignado al modelo que no es.
- La carga una migración. Si un modelo ya existe, se deja como está. Si una marca ya estaba
  escrita de otra forma, se respeta la que hay (`VEH-R006`).
- Son modelos corrientes: el `admin` puede corregirlos y borrarlos, y no vuelven a aparecer.

## Dependencias

- Depende de E2: `Principal`, `AuditLog` y las rutas protegidas.
- Entrega modelos y coches a E18, E5, E8 y E9.
- No emite eventos de dominio.

## Pendiente para otros módulos

- **E18.** Añade el cliente al coche, y decide quién elimina un coche para siempre. `DATA-R005`
  se lo asigna al `admin`, que no puede ver los coches de otros talleres (`WKS-R005`). La
  propuesta es que lo haga el `owner` con los suyos.
- **E5.** Al borrar un modelo, sus documentos deben pasar al elegido, igual que los coches.

## Preguntas abiertas

- Ninguna.
