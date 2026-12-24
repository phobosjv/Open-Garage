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
- Desde E18, asociar un coche a un cliente y eliminar para siempre uno archivado.
- Una foto de portada en cada coche, para reconocerlo de un vistazo.
- Lista de partida con marcas y modelos habituales.

## Fuera de alcance

- Pantallas: empiezan en E8. Hasta entonces se prueba desde `/api/docs`, en desarrollo.
- La ficha del cliente: es de [`customers`](customers_spec.md).
- Asociar un documento a un modelo o a un coche: es de [`documents`](documents_spec.md).
- Obtener los datos a partir del VIN: es de `sources`.
- Varias fotos por coche. Las de una avería o una reparación son documentos (`DOC-R014`).
- Foto en los modelos: son comunes, y la portada es de un coche concreto.
- Historial de kilómetros e intervenciones (Fase 2).

## Entidades y ciclo de vida

| Entidad | Descripción | De quién es | Estados |
|---|---|---|---|
| `VehicleModel` | Un modelo con un motor concreto: «SEAT Ibiza, 1999-2002, diésel, 1.896 cc, 90 CV» | Común | Existe o se borra |
| `VehicleUnit` | Un coche concreto | Privado del taller | Activo o archivado. Archivado, se puede eliminar |

Un mismo coche con dos motores son dos modelos, porque su documentación es distinta. Un
documento que sirva para ambos se vinculará a los dos (`DOC-R002`).

## Quién puede hacer qué

| Acción | `user` | `owner` | `admin` |
|---|---|---|---|
| Consultar y crear modelos | Sí | Sí | Sí |
| Corregir y borrar modelos | No | No | Sí |
| Eliminar para siempre un coche archivado de su taller | No | Sí | Sí |
| Todo lo demás relativo a los coches de su taller | Sí | Sí | Sí |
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
| `VEH-R007` | Un modelo con coches o documentos solo se borra si se elige otro para ellos. El borrado es definitivo. |
| `VEH-R008` | Un coche se archiva, conserva sus datos y se puede recuperar. Solo el responsable del taller lo elimina para siempre, y solo si ya está archivado. |
| `VEH-R009` | Un coche puede tener una foto de portada, privada de su taller. La pone, la cambia y la quita cualquier cuenta del taller. |
| `VEH-R010` | La foto de portada se guarda reducida, en proporción 4:3 y sin la ubicación ni los demás datos que le añade el móvil. No se conserva la original. |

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
  `admin` puede unirlos. Se le dice que hay coches o documentos que usan el modelo, pero no cuáles,
  cuántos ni de quién (`WKS-R005`).
- **`VEH-R008`.** Hacen falta dos pasos para perder un coche, y el segundo solo lo da el
  responsable. Lo decidió el propietario el 2026-12-23. Antes, un coche solo se archivaba. Los
  documentos privados que solo eran de ese coche van a la papelera (`DOC-R013`). La pantalla lo
  avisará antes.
- **`VEH-R009`.** La portada no es un documento: no tiene título ni categoría, no se busca y no
  se puede compartir. Al archivar el coche se conserva, y al eliminarlo se borra con él. También
  se puede poner o cambiar en uno archivado.
- **`VEH-R010`.** Todas quedan en JPG, de 1.200 × 900 píxeles como mucho y unos 200 KB. Una más
  pequeña no se amplía. Quien quiera conservar la original puede subirla como documento.

El propietario pidió la foto de portada el 2026-12-23.

## Excepciones a reglas existentes

| Regla | Excepción | Motivo |
|---|---|---|
| `DATA-R005` | Un modelo se borra de forma definitiva, sin papelera (`VEH-R007`) | Son datos públicos, ningún coche se queda sin modelo y volver a crearlo cuesta lo mismo que recuperarlo |
| `DATA-R005` | Un coche archivado lo elimina el responsable, no el `admin` (`VEH-R008`) | El `admin` no puede ver los coches de otros talleres (`WKS-R005`) |
| `DATA-R005` | La foto de portada se borra de forma definitiva al quitarla o cambiarla (`VEH-R009`) | Solo sirve para reconocer el coche, y se vuelve a hacer en un momento |

## Invariantes

- Todo coche pertenece a un taller y tiene un modelo que existe.
- Un coche no cambia nunca de taller.
- Un coche tiene como mucho un cliente, y es de su mismo taller (`CUS-R002`, `CUS-R003`).
- Dentro de un taller no hay dos coches con el mismo VIN, tampoco archivados.
- Un coche tiene como mucho una foto de portada, y ninguna foto es de dos coches.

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
| Cliente | No | Existe, y es del mismo taller |
| Notas | No | Hasta 2.000 caracteres |

No se comprueba el dígito de control del VIN: en Europa no es obligatorio, y se rechazarían
números correctos.

**Foto de portada, tal como llega al servidor**

| Dato | Regla |
|---|---|
| Formato | JPG. Se mira el contenido, no el nombre (`SEC-R009`) |
| Tamaño | Hasta 1 MB, y ningún lado de más de 4.100 píxeles |
| Proporción | 4:3 en horizontal, una vez girada como indica la propia foto. Se admite un 1 % de diferencia, que se recorta |

Son límites para lo que envía la pantalla, no para la persona: ver el apartado siguiente.

## Elegir, recortar y reducir la foto

La pantalla está en [`web`](web_spec.md). Lo que hace:

- **Elegir una foto o hacerla.** En el móvil se abren su cámara o su galería, sin instalar nada ni
  dar permisos. Vale cualquier formato que el navegador sepa abrir, también el de los iPhone.
- **Recortar, solo si hace falta.** Es la proporción normal de una foto de móvil en horizontal, así
  que casi nunca lo hará. Si no la tiene, se muestra la foto con un marco 4:3 que se mueve y se
  amplía, ya centrado. Al terminar se ve cómo queda antes de guardar.
- **Reducir antes de enviar.** De una foto de 5 MB se envían unos 300 KB: con datos móviles se
  nota, y la ubicación no llega a salir del teléfono.

El servidor no se fía de lo que recibe. Comprueba el formato, el tamaño y la proporción, y vuelve a
guardar la foto él mismo. Así todas quedan iguales y sin datos ocultos, vengan de donde vengan.

**Por qué solo JPG.** El 2026-12-23 se midió en el servidor cuánta memoria gasta reducir una foto.
Un PNG de 160 KB preparado a propósito ocupa más de 400 MB, y un WebP de 89 KB, más de 600: tumbarían
la aplicación. Una JPG normal ocupa 35 MB, y la peor que admiten estos límites, unos 100.

## Errores esperados

| Código | Cuándo | Qué ve el usuario |
|---|---|---|
| `permission_denied` | Corrige o borra un modelo quien no es `admin` | «No tienes permiso para esta operación» |
| `not_found` | El modelo no existe | «No se encontró el modelo» |
| `not_found` | El coche no existe o es de otro taller | «No se encontró el coche» |
| `conflict` | Modelo repetido | «Ese modelo ya existe» |
| `conflict` | Borrar un modelo con coches sin elegir otro | «Hay coches de este modelo. Elige otro para ellos antes de borrarlo» |
| `conflict` | Borrar un modelo sin coches, pero con documentos, sin elegir otro | «Hay documentos de este modelo. Elige otro para ellos antes de borrarlo» |
| `conflict` | VIN de un coche activo del taller | «Ya tienes un coche con ese VIN» |
| `conflict` | VIN de un coche archivado del taller | «Ya tienes un coche con ese VIN, pero está archivado» |
| `validation_error` | Falta la motorización | «Indica el código de motor, o la cilindrada y la potencia» |
| `validation_error` | Falta la motorización de un eléctrico | «Indica el código de motor o la potencia» |
| `validation_error` | Eléctrico con cilindrada | «Un vehículo eléctrico no tiene cilindrada» |
| `validation_error` | Años al revés | «El último año no puede ser anterior al primero» |
| `validation_error` | VIN no válido | «El VIN debe tener 17 letras o números, sin I, O ni Q» |
| `validation_error` | El modelo elegido no existe | «El modelo elegido no existe» |
| `validation_error` | El cliente elegido no existe o es de otro taller | «El cliente elegido no existe» |
| `permission_denied` | Elimina un coche quien no es responsable | «No tienes permiso para esta operación» |
| `conflict` | Eliminar un coche que no está archivado | «Archiva el coche antes de eliminarlo» |
| `not_found` | Se pide la foto de un coche que no tiene | «El coche no tiene foto» |
| `validation_error` | La foto no es JPG, está dañada o no hay ninguna | «La foto debe ser un JPG que se pueda abrir» |
| `validation_error` | Algún lado pasa de 4.100 píxeles | «La foto es demasiado grande. Redúcela a 4.100 píxeles de lado como mucho» |
| `validation_error` | No tiene la proporción | «Recorta la foto en proporción 4:3, en horizontal» |
| `file_too_large` | Pasa de 1 MB | «La foto supera el máximo de 1 MB» |
| `storage_full` | Quedarían menos de 2 GB libres | «No queda espacio para guardar la foto» |

## Privacidad

- Alias, matrícula, VIN y notas son privados del taller y no salen a una IA externa
  (`DATA-R011`). Tampoco aparecen en los registros, en `audit_log` ni en los mensajes de error.
- Un modelo lo ven todos los talleres: no debe contener datos de un cliente ni de un coche
  concreto (`DATA-R013`). La aplicación no puede comprobarlo. La pantalla lo avisará.
- El alias y las notas del coche tampoco son sitio para datos de clientes: van en su ficha
  ([`customers`](customers_spec.md)). Si se borra el cliente, el coche los conserva.
- En la foto se suele ver la matrícula, y puede salir alguien. Es privada del taller, no sale a una
  IA externa, y en el disco su nombre no dice de qué coche es.
- El navegador guarda una copia de las fotos que ya ha mostrado, para no volver a pedirlas. En un
  ordenador compartido siguen en él después de cerrar la sesión, aunque la aplicación no las enseña.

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

- **E8 y E9.** La pantalla para elegir, recortar y reducir la foto, y mostrarla en la lista y en la
  ficha.
- **E11.** Comprobar que cada foto de portada tiene su fichero y que no sobra ninguno, igual que con
  los documentos.

## Preguntas abiertas

- Ninguna.
