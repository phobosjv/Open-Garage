# Criterios de aceptación — `obd`

> Fuente de verdad de los tests (`TEST-R002`). Se escriben antes del código y no se
> modifican para que pasen (`TEST-R001`).

Salvo que se diga otra cosa, quien actúa es un `user`. Los criterios de la API usan un catálogo
pequeño e inventado. Los del catálogo de partida (AC-401 a AC-405) usan el de verdad.

## Camino feliz

### AC-001 — Buscar un código entero
- **Dado** el genérico «P0300» y otros que empiezan por «P030»
- **Cuando** se busca «p0300»
- **Entonces** sale «P0300» y ningún otro.

### AC-002 — Buscar por el principio
- **Dado** los códigos «P0300», «P0301», «P0420» y «C0300»
- **Cuando** se busca «p 030»
- **Entonces** salen «P0300» y «P0301», en ese orden.

### AC-003 — Buscar por palabras en español
- **Dado** un código titulado «Fallo de encendido en el cilindro 1» y otro titulado «Fallo del sensor
  de oxígeno»
- **Cuando** se busca «ENCENDIDO fallo»
- **Entonces** sale solo el primero.

### AC-004 — Buscar por palabras en inglés
- **Dado** un código traducido cuyo título original es «Random/Multiple Cylinder Misfire Detected»
- **Cuando** se busca «misfire»
- **Entonces** sale ese código.

### AC-005 — La ficha de un genérico
- **Dado** un genérico del catálogo con descripción sin traducir, tres causas de probabilidad baja,
  alta y media, y dos síntomas
- **Cuando** se pide
- **Entonces** llega con su título en español, la descripción en inglés y `description_language`
  `en`, las causas de la más a la menos probable, los síntomas, `origin` `obdex` e
  `is_machine_translation` cierto.

### AC-006 — La ficha de uno de marca
- **Dado** un código de marca del catálogo
- **Cuando** se pide
- **Entonces** llega con su marca, su título, sin descripción, sin causas ni síntomas y con `origin`
  `manufacturer_list`.

### AC-007 — Escribir y cambiar una nota
- **Dado** un código
- **Cuando** se escribe una nota de varias líneas, se modifica y se piden las notas
- **Entonces** sale con el texto nuevo, sus saltos de línea, `is_own` cierto y `updated_at` puesto.
- **Y** otra cuenta del mismo taller la ve, con `is_own` falso.

### AC-008 — Borrar notas
- **Dado** dos notas de un código, de personas distintas del mismo taller
- **Cuando** cada una borra la suya, y el `owner` la de otra persona
- **Entonces** responde 204 las tres veces, y ya no salen.

### AC-009 — El `admin` añade un código
- **Dado** que no hay ningún «P1234» de Seat
- **Cuando** el `admin` añade «p1 234» de «Seat» con título, una causa y un síntoma
- **Entonces** responde 201, con el código «P1234», la marca «Seat», `origin` `admin`,
  `is_machine_translation` falso y `edited_at` `null`.
- **Y** se encuentra al buscar «P1234».

### AC-010 — El `admin` corrige un código
- **Dado** un genérico del catálogo con título, causas y síntomas traducidos
- **Cuando** el `admin` cambia solo el título
- **Entonces** responde 200, con el título nuevo y `edited_at` puesto.
- **Y** `is_machine_translation` sigue cierto: las causas y los síntomas siguen siendo traducción.

### AC-011 — El `admin` borra un código
- **Dado** un código
- **Cuando** el `admin` lo borra
- **Entonces** responde 204. Al pedirlo, 404, y no sale al buscarlo.

### AC-012 — Los documentos que lo mencionan
- **Dado** un documento del taller cuyo texto dice «P0420», otro compartido por otro taller que lo dice
  también, y uno privado de otro taller que también lo dice
- **Cuando** se buscan documentos con el texto «p0420», buscando dentro
- **Entonces** salen los dos primeros y no el tercero (`OBD-R008`).

### AC-013 — Un código de Volkswagen vale para su grupo
- **Dado** el «P1102» de «Volkswagen» y el genérico «P0300»
- **Cuando** se busca cada uno y se pide su ficha
- **Entonces** el de Volkswagen llega, en la lista y en la ficha, con `also_for`
  `["Audi", "Cupra", "Seat", "Skoda"]`, y el genérico, con `also_for` vacío (`OBD-R009`).

### AC-014 — Un código de Peugeot vale para Citroën
- **Dado** un código de «Peugeot»
- **Cuando** se busca y se pide su ficha
- **Entonces** llega, en la lista y en la ficha, con `also_for` `["Citroën"]` (`OBD-R009`).

## Casos límite

### AC-101 — El mismo código en varias marcas
- **Dado** el genérico «P1234» y los de «Seat» y «Ford» con el mismo código
- **Cuando** se busca «P1234»
- **Entonces** salen los tres: primero el genérico, después el de Ford y después el de Seat.

### AC-102 — Sin texto y por páginas
- **Dado** más códigos de los que caben en una página
- **Cuando** se busca sin texto, en páginas seguidas
- **Entonces** al juntarlas salen todos, por orden de código y sin repetir ninguno.

### AC-103 — El principio de una palabra
- **Dado** un código titulado «Fallo de encendido»
- **Cuando** se busca «encend»
- **Entonces** sale.

### AC-104 — Algo que no es un código
- **Dado** el catálogo
- **Cuando** se busca «P9999»
- **Entonces** se busca como palabras y responde 200 con la colección vacía.

### AC-105 — Las notas sobreviven al código
- **Dado** un código de marca con una nota del taller
- **Cuando** el `admin` lo borra y vuelve a crear el mismo código con la misma marca
- **Entonces** la nota vuelve a salir (`OBD-R006`).

### AC-106 — La marca escrita de otra forma
- **Dado** el «P1234» de «Seat»
- **Cuando** el `admin` añade «P1234» de «SEAT»
- **Entonces** responde 409, con `existing_id` el que ya existe.

### AC-107 — Corregir con lo mismo
- **Dado** un código
- **Cuando** el `admin` envía su título tal como está
- **Entonces** responde 200, y el título cuenta como corregido (`OBD-R005`).

### AC-108 — Una versión nueva respeta lo corregido
- **Dado** un código del catálogo cuyo título ha corregido el `admin`
- **Cuando** una versión nueva del catálogo trae otro título y la descripción traducida
- **Entonces** el título sigue siendo el del `admin`, y la descripción pasa a español con
  `description_language` `es`.

### AC-109 — Una versión nueva no añade ni quita códigos
- **Dado** un código del catálogo que el `admin` ha borrado
- **Cuando** una versión nueva del catálogo trae ese código y otro que no existe
- **Entonces** no aparece ninguno de los dos, y los demás códigos siguen.

### AC-110 — Vaciar y sustituir listas
- **Dado** un código con causas y síntomas
- **Cuando** el `admin` envía `causes` vacía y `symptoms` con uno nuevo
- **Entonces** se queda sin causas y solo con ese síntoma.

### AC-111 — Un código propio de una marca del grupo
- **Dado** el «P1234» de «Volkswagen», con una nota del taller, y un «P1234» de «Seat» que añade el
  `admin`
- **Cuando** se busca «P1234» y se piden las notas de cada uno
- **Entonces** salen los dos, primero el de Seat y después el de Volkswagen; el de Seat, con
  `also_for` vacío y sin la nota, que sigue en el de Volkswagen.

### AC-112 — Volkswagen escrito de otra forma
- **Dado** un código nuevo que el `admin` añade con la marca «VOLKSWAGEN»
- **Cuando** se pide
- **Entonces** llega con la marca tal como se escribió y con `also_for` del grupo (`VEH-R006`).

## Errores, permisos y privacidad

### AC-201 — Solo el `admin` cambia el catálogo
- **Dado** un `user` y un `owner`
- **Cuando** intentan añadir, corregir o borrar un código
- **Entonces** responde 403, exista o no el código, y nada cambia.

### AC-202 — Las notas de otro taller
- **Dado** dos talleres con notas sobre el mismo código
- **Cuando** cada uno pide las notas, y pide, modifica o borra por su identificador una del otro
- **Entonces** cada uno ve solo las suyas, y lo demás responde 404 sin cambiar nada (`TEST-R010`).

### AC-203 — La nota de otra persona
- **Dado** una nota de otra persona del mismo taller
- **Cuando** un `user` la modifica o la borra
- **Entonces** responde 403 y no cambia.

### AC-204 — El `admin` y las notas de otros talleres
- **Dado** notas de otro taller
- **Cuando** el `admin` pide las notas del código
- **Entonces** ve solo las de su taller (`WKS-R005`).

### AC-205 — Datos no válidos
- **Dado** el `admin`
- **Cuando** envía el código «P4000», «X0100» o «P00G0», una marca solo con signos, un título de 201
  caracteres, una descripción de 3.001, once causas, una causa de 301 caracteres o una probabilidad
  que no existe
- **Entonces** responde 422 cada vez, con el campo en `details.fields`.
- **Y** una nota vacía o de 4.001 caracteres también responde 422.

### AC-206 — No se cambia el código ni la marca
- **Dado** un código
- **Cuando** el `admin` envía `code` o `brand` al corregirlo
- **Entonces** responde 422 y no cambia.

### AC-207 — Lo que no existe
- **Dado** un identificador que no es de ningún código
- **Cuando** se pide, se corrige, se borra, o se piden o escriben sus notas
- **Entonces** responde 404.
- **Y** una nota de otro código, pedida por este, también responde 404.

### AC-208 — Lo buscado y las notas no quedan en los registros
- **Dado** una búsqueda de «P0300 bobina» y una nota con un texto inventado
- **Cuando** se busca, se escribe, se modifica y se borra la nota, y falla la base de datos
- **Entonces** ni lo buscado ni el texto de la nota aparecen en los registros ni en `audit_log`
  (`SEA-R006`, `DATA-R009`).

### AC-209 — El registro de acciones
- **Dado** el `admin`
- **Cuando** añade, corrige y borra un código
- **Entonces** `audit_log` tiene `trouble_code.created`, `trouble_code.updated` y
  `trouble_code.deleted`, con el código y la marca.
- **Y** escribir o borrar notas no deja nada en `audit_log`.

### AC-210 — Sin sesión
- **Dado** nadie con sesión
- **Cuando** se pide cualquier ruta de este módulo
- **Entonces** responde 401 (`SEC-R005`).

## Degradación

### AC-301 — Sin IA y sin internet
- **Dado** `LLM_ENABLED=false` y sin salida a internet
- **Cuando** se usa el módulo
- **Entonces** todo funciona con normalidad: el catálogo ya está en la base de datos.

## El catálogo de partida

### AC-401 — Los genéricos
- **Dado** una base de datos nueva, tras las migraciones
- **Cuando** se mira el catálogo
- **Entonces** están los 9.533 códigos de OBDex, sin marca, con título, causas y síntomas en español y
  con su original en inglés.
- **Y** ninguno tiene coste ni horas de reparación.

### AC-402 — Los de marca
- **Dado** la misma base de datos
- **Cuando** se miran los códigos de marca
- **Entonces** están todos los de la lista que dicen su marca, cada uno con ella y con su título en
  español, y ninguno de los que no la dicen.

### AC-403 — La traducción no cambia los datos
- **Dado** el catálogo de partida
- **Cuando** se compara cada texto traducido con su original
- **Entonces** tienen los mismos códigos, números de banco, sensor y cilindro, cifras y unidades, y los
  términos del glosario se traducen siempre igual.

### AC-404 — La muestra revisada
- **Dado** unos 50 códigos comunes traducidos
- **Cuando** el propietario los revisa
- **Entonces** los da por buenos, o se corrige la forma de traducir antes de seguir con el resto.

### AC-405 — Las licencias
- **Dado** el repositorio
- **Cuando** se busca el aviso de las fuentes del catálogo
- **Entonces** está el de la licencia MIT de la lista de códigos de marca, el reconocimiento a OBDex
  y la cita de OBDb con su licencia, CC-BY-SA-4.0, que dice que la traducción de sus textos sigue
  con la misma.

### AC-406 — Los de OBDb
- **Dado** la misma base de datos
- **Cuando** se miran los códigos con `origin` `obdb`
- **Entonces** están los de Volkswagen, Hyundai, Peugeot y Nissan de OBDb que la lista no trae con
  el mismo código y la misma marca, con su título en español.
- **Y** ninguno repite un código y una marca de la lista.

## Pantallas

### AC-501 — En el menú
- **Dado** una cuenta de cualquier rol
- **Cuando** abre el menú
- **Entonces** está «Códigos de avería», y lleva a la búsqueda.

### AC-502 — Buscar y abrir
- **Dado** el catálogo
- **Cuando** se busca «p0300» y se abre el resultado
- **Entonces** la lista dice el código, la marca si la tiene y el título, y la ficha muestra el título,
  la descripción, las causas con su probabilidad, los síntomas y de dónde salen.
- **Y** lo buscado no aparece en la dirección de la página (`WEB-R002`).

### AC-503 — Los avisos de la ficha
- **Dado** un código con la descripción sin traducir y otro corregido por el `admin`
- **Cuando** se abren
- **Entonces** el primero avisa de que la descripción está en inglés y de que es una traducción
  automática, y el segundo dice cuándo lo corrigió la administración.

### AC-504 — Los documentos de la ficha
- **Dado** documentos que mencionan el código
- **Cuando** se abre su ficha
- **Entonces** salen, como en la búsqueda, con un enlace para verlos todos.

### AC-505 — Las notas en la ficha
- **Dado** la ficha de un código
- **Cuando** se escribe una nota, se modifica y se borra
- **Entonces** cada cambio se ve al momento. Borrar pregunta antes (`WEB-R009`).
- **Y** a un `user` no se le ofrece borrar las de otras personas.

### AC-506 — Lo del `admin`
- **Dado** el `admin` y un `owner`
- **Cuando** abren la búsqueda y una ficha
- **Entonces** el `admin` ve «Añadir código», «Corregir» y «Borrar», y el `owner` no.
- **Y** borrar pregunta antes y dice que es definitivo.

### AC-507 — Sin resultados
- **Dado** el catálogo
- **Cuando** se busca algo que no sale
- **Entonces** lo dice, y sugiere probar con el principio del código.

### AC-508 — Con el teclado y en pantallas pequeñas
- **Dado** las pantallas de este módulo
- **Cuando** se usan solo con el teclado, con un lector de pantalla y a 320 px de ancho
- **Entonces** todo se puede hacer y nada se sale de la pantalla (`WEB-R008`).

### AC-509 — Las marcas del grupo en pantalla
- **Dado** el «P1102» de «Volkswagen»
- **Cuando** se busca y se abre
- **Entonces** la fila y la ficha dicen que vale también para Audi, Cupra, Seat y Skoda.

## Cómo se comprueba cada uno

| Criterios | Dónde |
|---|---|
| Validaciones, el código, la búsqueda partida y `OBD-R005` | `backend/tests/unit/`, sin base de datos (`TEST-R003`) |
| AC-001 a AC-301 | `backend/tests/integration/`, con SQLite real |
| AC-202 y AC-204 | Además, prueba de aislamiento del repositorio de notas con dos talleres (`TEST-R010`) |
| AC-401, AC-402, AC-403 y AC-406 | `backend/tests/integration/`, con la migración de verdad, y el guion que prepara el catálogo |
| AC-404 | A mano, por el propietario |
| AC-405 | A mano, al revisar el cambio |
| AC-501 a AC-509 | Recorridos de la web con Playwright, y a mano con un lector de pantalla |

## Trazabilidad

| Regla | Criterios |
|---|---|
| `OBD-R001` | AC-009, AC-010, AC-011, AC-201, AC-506 |
| `OBD-R002` | AC-001, AC-009, AC-101, AC-106, AC-206 |
| `OBD-R003` | AC-005, AC-006, AC-108, AC-503 |
| `OBD-R004` | AC-005, AC-006, AC-009, AC-010, AC-401, AC-406, AC-503 |
| `OBD-R005` | AC-010, AC-107, AC-108, AC-109 |
| `OBD-R006` | AC-011, AC-105 |
| `OBD-R007` | AC-007, AC-008, AC-202, AC-203, AC-505 |
| `OBD-R008` | AC-012, AC-504 |
| `OBD-R009` | AC-013, AC-014, AC-111, AC-112, AC-509 |
| `WKS-R001` a `WKS-R005` | AC-202, AC-204 |
| `SEA-R006` | AC-208, AC-502 |
| `SEC-R005` | AC-210 |
| `API-R003` | AC-205, AC-206 |
| `API-R004` | AC-102 |
| `DATA-R004` | AC-401, AC-403 |
| `DATA-R009` | AC-208, AC-209 |
| `PERS-R004` | AC-401, AC-402, AC-406 |
| `WEB-R002`, `WEB-R008`, `WEB-R009` | AC-502, AC-505, AC-506, AC-508 |
