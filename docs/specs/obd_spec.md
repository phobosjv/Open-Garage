# Spec — `obd`

- **Contexto:** `obd`
- **Épica:** `E10`
- **Estado:** aprobada
- **ADRs relacionados:** 0012, 0020, 0030, 0031, 0032

## Propósito

Saber qué significa un código de avería sin salir de la aplicación y sin internet: qué es, por qué
suele pasar, qué se nota, qué documentos lo nombran y qué apuntó el taller la última vez.

## Alcance

- Un catálogo común de códigos OBD2: los genéricos y los de marca, en español (ADR-0030). Los de
  Volkswagen valen también para Audi, Cupra, Seat y Skoda (ADR-0031), y los de Peugeot, para
  Citroën (ADR-0032).
- Buscar un código por su número, por su principio o por palabras de su título.
- La ficha de un código: título, descripción, causas y síntomas, de dónde salen esos textos, los
  documentos que lo mencionan y las notas del taller.
- Notas privadas de cada taller sobre un código.
- Que el `admin` añada, corrija y borre códigos.
- Las pantallas de todo lo anterior y su sitio en el menú.

## Fuera de alcance

- Leer los códigos del coche con un lector OBD2, o borrarlos.
- Los datos en vivo del motor (PID) que también publica OBDex.
- El coste y las horas de reparación, los códigos relacionados, los testigos que enciende y el
  alemán, aunque OBDex los traiga.
- Buscar códigos o notas desde la búsqueda general, y ver los códigos de la marca en la ficha de un
  coche.
- Un registro de los códigos que ha tenido cada coche: es el de intervenciones, de la Fase 2.
- Traducir las descripciones: llegan después, por tandas (ADR-0030).

## Entidades y ciclo de vida

| Entidad | Descripción | De quién es | Estados |
|---|---|---|---|
| `TroubleCode` | Un código de avería con su significado | Común a todos los talleres | Existe o se borra |
| `TroubleCodeNote` | Lo que un taller apunta sobre un código | Privado del taller | Existe o se borra |

El **sistema** de un código sale de su primera letra: `P` motor y transmisión, `C` chasis, `B`
carrocería, `U` comunicaciones entre centralitas.

## Quién puede hacer qué

| Acción | `user` | `owner` | `admin` |
|---|---|---|---|
| Buscar códigos y ver su ficha | Sí | Sí | Sí |
| Escribir notas, y modificar y borrar las suyas | Sí | Sí | Sí |
| Borrar las notas de otra persona de su taller | No | Sí | Sí |
| Añadir, corregir y borrar códigos | No | No | Sí |
| Ver las notas de otro taller | No | No | No |

Los documentos que menciona la ficha son los que esa cuenta ya ve al buscar.

## Reglas de negocio

| ID | Regla |
|---|---|
| `OBD-R001` | El catálogo de códigos de avería es común a todos los talleres. Lo consulta cualquier cuenta; solo el `admin` añade, corrige y borra códigos. |
| `OBD-R002` | Un código se identifica por el código y la marca. Los genéricos no llevan marca. No hay dos iguales, y la marca se compara como en `VEH-R006`. El código y la marca no se cambian. |
| `OBD-R003` | Cada código tiene título, y puede tener descripción, causas y síntomas. Se muestran en español. Una descripción aún sin traducir se muestra en inglés, avisándolo. |
| `OBD-R004` | Cada código dice de dónde salen sus textos y si son una traducción automática. Se conserva el original en inglés de lo traducido. |
| `OBD-R005` | Las versiones nuevas del catálogo solo cambian textos: no añaden ni quitan códigos, y no tocan los textos que ha corregido el `admin`. |
| `OBD-R006` | Borrar un código es definitivo. Las notas de los talleres sobre él se conservan, y vuelven si se crea otra vez con el mismo código y la misma marca. |
| `OBD-R007` | Las notas de un código son privadas del taller. Una nota es un texto. La modifica quien la escribió; la borran esa persona y el responsable del taller. Borrarla es definitivo. |
| `OBD-R008` | La ficha de un código muestra los documentos que lo mencionan, con el mismo filtro que la búsqueda (`WKS-R006`). |
| `OBD-R009` | Los códigos de Volkswagen valen también para Audi, Cupra, Seat y Skoda, y los de Peugeot, para Citroën, y lo dicen. Esas marcas pueden tener además códigos propios. |

Aclaraciones:

- **`OBD-R002`.** «P1000» de Ford y «P1000» de Mazda son dos códigos; «P0300» genérico es uno. Para
  cambiar el código o la marca, se borra y se crea otro.
- **`OBD-R004`.** Hay cuatro orígenes: OBDex, la lista de códigos de marca, OBDb y el `admin`.
  Cuando el `admin` corrige un código, la ficha dice que lo ha corregido y cuándo. Dice que tiene
  traducción automática mientras le quede algún texto traducido que el `admin` no haya corregido.
- **`OBD-R005`.** Cuenta cada texto por separado: título, descripción, causas y síntomas. Si el `admin`
  corrige el título, la descripción sigue llegando traducida en su tanda. Añadir o quitar códigos del
  catálogo de partida exige otra decisión.
- **`OBD-R006`.** Las notas van con el código y la marca, no con la ficha del catálogo. El `admin` no
  ve ni borra las notas de otros talleres (`WKS-R005`).
- **`OBD-R008`.** Es la búsqueda de siempre, con el código como texto y buscando dentro de los
  documentos y de las anotaciones del taller. No añade ninguna ruta.
- **`OBD-R009`.** Son códigos del grupo entero (ADR-0031 y ADR-0032). La lista de marcas es fija, y
  las marcas se comparan como en `VEH-R006`: vale para todo código de Volkswagen o de Peugeot,
  también los que añade el `admin`. Un código propio de Seat es otro código (`OBD-R002`) y sale
  junto al de Volkswagen. Las notas sobre el de Volkswagen son de ese código, sea cual sea el coche
  del taller.

## Buscar

- **Un código o su principio**: una letra `P`, `C`, `B` o `U`, y después hasta cuatro cifras o letras de
  la `A` a la `F`, en mayúsculas o minúsculas y con espacios o sin ellos. Salen los códigos que
  empiezan así. Con el código entero, sale ese código: el genérico y los de cada marca.
- **Palabras**: salen los códigos cuyo título, en español o en inglés, las tiene todas. No cuentan
  las mayúsculas ni las tildes, y una palabra vale si es el principio de otra.
- **Sin texto**: todos.
- Siempre por orden de código. Con el mismo código, primero el genérico y después por marca.
- Un código de Volkswagen o de Peugeot sale una vez, con su marca, y no una por cada marca para la
  que vale (`OBD-R009`).
- Lo que se busca no se guarda ni va en la dirección (`SEA-R006`).

## Invariantes

- No hay dos códigos con el mismo código y la misma marca.
- Toda nota pertenece a un taller y a una cuenta de ese taller, y no cambia de taller.
- Un texto traducido conserva su original en inglés hasta que el `admin` lo corrige.

## Validaciones

Los textos se guardan sin espacios en los extremos ni repetidos. La descripción y las notas
conservan sus saltos de línea. Todo lo que no se cumpla responde `validation_error`.

| Campo | Obligatorio | Regla |
|---|---|---|
| Código | Al crear | Una letra `P`, `C`, `B` o `U`, una cifra del 0 al 3 y tres cifras o letras de la `A` a la `F`. Se admite en minúsculas y con espacios, y se guarda en mayúsculas y sin ellos |
| Marca | No | De 1 a 40 caracteres, con alguna letra o número. Sin ella, es genérico |
| Título | Sí | De 1 a 200 caracteres |
| Descripción | No | Hasta 3.000 caracteres |
| Causas | No | Hasta 10. Cada una, de 1 a 300 caracteres, con su probabilidad: alta, media, baja o sin indicar |
| Síntomas | No | Hasta 10. Cada uno, de 1 a 300 caracteres |
| Nota | Sí | De 1 a 4.000 caracteres |
| Búsqueda | No | Hasta 200 caracteres y 10 palabras |

## Errores esperados

| Código | Cuándo | Qué ve el usuario |
|---|---|---|
| `permission_denied` | Quien no es `admin` añade, corrige o borra un código | «No tienes permiso para esta operación» |
| `permission_denied` | Modifica una nota quien no la escribió, o la borra quien tampoco es responsable | «No tienes permiso para esta operación» |
| `not_found` | El código no existe | «No se encontró el código» |
| `not_found` | La nota no existe, es de otro taller o de otro código | «No se encontró la nota» |
| `conflict` | Ya hay un código con ese código y esa marca | «Ese código ya existe» |
| `validation_error` | Un dato no es válido | El mensaje de cada campo |

## El catálogo de partida

Entra con una migración y un fichero de datos al lado (`PERS-R004`, ADR-0030):

- **Genéricos**: los 9.533 de OBDex, con título, descripción, causas con su probabilidad y síntomas.
- **De marca**: los de la lista de códigos de marca que dicen su marca, solo con su título. Las marcas
  que repiten la misma lista, como las de General Motors, la llevan cada una.
- **De OBDb**: los de marca que la lista no trae con el mismo código y la misma marca, solo con su
  título: de Volkswagen, Hyundai, Peugeot y Nissan (ADR-0032).
- **En español**: títulos, causas, síntomas y códigos de marca. Las descripciones se quedan en inglés,
  y llegan traducidas por tandas, cada una con su migración (`OBD-R005`).
- La traducción se comprueba sola antes de guardarla: no cambia ningún código, banco, sensor,
  cilindro, número ni unidad, y sigue un glosario fijo.

Su origen, sus licencias y cómo se tradujo están en
[`data_governance.md`](../governance/data_governance.md).

## Pantallas

- **En el menú**, «Códigos de avería», para todas las cuentas.
- **Buscar**: una caja de búsqueda y la lista de resultados, por páginas. Cada fila dice el código, la
  marca si la tiene y el título; los de Volkswagen y Peugeot dicen también para qué otras marcas
  valen. Una búsqueda sin resultados lo dice, y sugiere probar con el principio del código.
- **La ficha** de un código:
  - su código, su marca y su sistema, y las otras marcas para las que vale, si las hay;
  - el título, la descripción, las causas, con su probabilidad, y los síntomas;
  - de dónde salen, y si es una traducción automática o la ha corregido la administración;
  - los documentos que lo mencionan, como en la búsqueda, con un enlace para verlos todos;
  - las notas del taller: escribir, modificar y borrar, como las anotaciones de un documento.
- **El `admin`** ve además, en la ficha, «Corregir» y «Borrar», y en la búsqueda, «Añadir código».
  Borrar pide confirmación y avisa de que es definitivo.

## Privacidad

- Los códigos son públicos (`05_data_rules.md`). Las notas son privadas del taller: no salen a una IA
  externa (`DATA-R011`) ni aparecen en los registros ni en `audit_log`.
- Lo que se busca no se guarda ni aparece en los registros (`SEA-R006`).

## Dependencias

- Depende de E2 (`Principal`, `AuditLog` y las rutas protegidas) y de E8 (la búsqueda de documentos,
  que usa la ficha).
- No importa nada de otros contextos (`ARCH-R002`). Compara las marcas con la misma norma que
  `vehicles` (`VEH-R006`). Para no importar su dominio, esa norma pasa a `shared/text.py` en la pieza
  del servidor, y `vehicles` la usa desde allí.
- No emite eventos de dominio.

## Orden de construcción

1. Esta especificación, sus contratos, sus criterios de aceptación y ADR-0030.
2. El catálogo de partida: el guion que lee las fuentes, el glosario, las comprobaciones y una
   primera tanda de unos 50 códigos comunes para que el propietario revise la muestra. Después, el
   resto, por tandas.
3. El servidor: tablas, carga del catálogo y consultas.
4. La API: buscar, la ficha, lo del `admin` y las notas.
5. Las pantallas.
6. Los manuales y la instalación.

## Preguntas abiertas

- Ninguna.
