# Criterios de aceptación — `vehicles`

> Fuente de verdad de los tests (`TEST-R002`). Se escriben antes del código y no se
> modifican para que pasen (`TEST-R001`).

Salvo que se diga otra cosa, quien actúa es un `user`, y existe el modelo «SEAT Ibiza,
1999-2002, diésel, 1.896 cc, 90 CV». Matrículas y VIN son inventados.

## Camino feliz

### AC-001 — Crear un modelo
- **Dado** una cuenta de cualquier rol
- **Cuando** crea un modelo nuevo
- **Entonces** responde 201, y lo ven las cuentas de todos los talleres.

### AC-002 — Dar de alta un coche
- **Dado** un modelo
- **Cuando** se da de alta un coche solo con el alias y el modelo
- **Entonces** responde 201 con el modelo completo, y los demás datos vacíos.
- **Y** aparece en la lista de su taller.

### AC-003 — Ficha completa
- **Dado** un modelo
- **Cuando** se da de alta un coche con todos los datos
- **Entonces** al consultarlo se reciben todos, con la matrícula y el VIN en mayúsculas y sin
  espacios ni guiones, y las notas con sus saltos de línea.

### AC-004 — Modificar un coche
- **Dado** un coche con matrícula y kilómetros
- **Cuando** se cambian los kilómetros y se envía la matrícula con `null`
- **Entonces** cambian los kilómetros, se vacía la matrícula y lo demás sigue igual.

### AC-005 — Archivar y recuperar
- **Dado** un coche con todos sus datos
- **Cuando** se archiva
- **Entonces** sale de la lista y aparece en la de archivados.
- **Y** al recuperarlo vuelve a la lista con todos sus datos.

### AC-006 — Buscar un modelo
- **Dado** varios modelos de varias marcas y tipos
- **Cuando** se busca «IBIZA seat», o se filtra por marca o por tipo
- **Entonces** salen solo los que cumplen todo lo pedido, por marca, nombre y primer año.

### AC-007 — Marcas existentes
- **Dado** modelos de tres marcas, varios de la misma
- **Cuando** se consultan las marcas
- **Entonces** sale cada una una sola vez, por orden alfabético.

### AC-008 — Corregir un modelo
- **Dado** un modelo que usan coches de dos talleres
- **Cuando** el `admin` corrige su potencia
- **Entonces** responde 200, y los dos talleres ven el dato corregido en sus coches.

### AC-009 — Borrar un modelo sin coches
- **Dado** un modelo que nadie usa
- **Cuando** el `admin` lo borra
- **Entonces** responde 204, desaparece y se puede volver a crear.

### AC-010 — Unir dos modelos
- **Dado** un modelo con un coche activo y otro archivado, en talleres distintos
- **Cuando** el `admin` lo borra indicando otro en su lugar
- **Entonces** responde 204, y los dos coches tienen el nuevo modelo y conservan lo demás.
- **Y** la respuesta no dice que hubiera coches.

### AC-011 — Lista de partida
- **Dado** una instalación nueva, o una anterior recién actualizada
- **Cuando** se consultan los modelos
- **Entonces** están los de la lista aprobada, todos cumplen las validaciones de la spec y no
  hay ninguno repetido.
- **Y** si alguno ya existía, sigue como estaba, con su identificador.
- **Y** si una marca ya existía escrita de otra forma, los nuevos usan esa.
- **Y** si el `admin` borra uno, no vuelve a aparecer.

### AC-012 — Eliminar un coche archivado
- **Dado** un coche archivado, con cliente y VIN
- **Cuando** lo elimina el `owner`, o el `admin` en su propio taller
- **Entonces** responde 204, y el coche deja de existir, también en la lista de archivados.
- **Y** su cliente sigue existiendo, y se puede dar de alta otro coche con ese VIN.
- **Y** `audit_log` guarda quién, cuál, cuándo y en qué taller.

### AC-013 — Borrar un modelo pasando sus documentos a otro
- **Dado** un modelo con documentos de dos talleres: privados, compartidos y en la papelera. Uno de
  ellos ya está vinculado también al modelo que lo va a sustituir
- **Cuando** el `admin` lo borra indicando ese otro
- **Entonces** responde 204, y todos quedan vinculados al nuevo, una sola vez, y conservan lo demás.

### AC-014 — Eliminar un coche con documentos
- **Dado** un coche archivado con siete documentos: uno privado solo suyo, otro también de otro
  coche, otro también de un modelo, otro general, otro de una marca, uno compartido por el taller y
  uno compartido por otro
- **Cuando** el `owner` elimina el coche
- **Entonces** el primero pasa a la papelera, con sus anotaciones. Los otros seis siguen donde
  estaban, sin ese coche.
- **Y** el primero se puede recuperar, y queda sin coche.

### AC-015 — Poner la foto de portada
- **Dado** un coche sin foto, y una foto 4:3 de 4.000 × 3.000 píxeles con la ubicación dentro
- **Cuando** una cuenta de su taller la pone
- **Entonces** responde 200, y el coche trae `photo_url`, también en la lista.
- **Y** al pedirla llega un JPG de 1.200 × 900 píxeles, sin la ubicación ni otros datos.

### AC-016 — Cambiar y quitar la foto
- **Dado** un coche con foto, que puso otra persona del taller
- **Cuando** un `user` la cambia
- **Entonces** `photo_url` es otra, se recibe la nueva y la anterior ya no está en el disco.
- **Y** al quitarla, `photo_url` es `null`, pedirla responde 404 y no queda ninguna en el disco.

### AC-017 — La foto acompaña al coche
- **Dado** un coche con foto
- **Cuando** se modifica, se archiva y se recupera
- **Entonces** conserva su foto.
- **Y** cuando el `owner` lo elimina, su foto desaparece del disco.

## Casos límite

### AC-101 — Modelos que parecen distintos
- **Dado** el «Mazda CX-5» con unos años y un motor
- **Cuando** se crea «MAZDA cx5» con los mismos años y motor
- **Entonces** responde 409 y devuelve el identificador del que ya existe.

### AC-102 — Modelos que parecen iguales
- **Dado** el modelo de partida
- **Cuando** se crea otro que solo cambia en el último año, en el combustible, en la potencia o
  en el código de motor
- **Entonces** responde 201.
- **Y** también si solo se diferencian en el `+`, como «206» y «206+».

### AC-103 — Una marca, una forma de escribirla
- **Dado** la marca «SEAT»
- **Cuando** se crea un modelo de «seat»
- **Entonces** queda con la marca «SEAT», y en la lista de marcas hay una sola.

### AC-104 — Corregir cómo se escribe una marca
- **Dado** dos modelos de «Citroen»
- **Cuando** el `admin` cambia la marca de uno por «Citroën»
- **Entonces** cambia en los dos.

### AC-105 — Motorización mínima
- **Dado** un modelo nuevo
- **Cuando** se crea solo con el código de motor, o solo con cilindrada y potencia, o es
  eléctrico y solo tiene la potencia
- **Entonces** responde 201.

### AC-106 — Modelo que se sigue fabricando
- **Dado** un modelo sin último año
- **Cuando** se crea dos veces
- **Entonces** la primera responde 201 y la segunda, 409.

### AC-107 — El mismo VIN en dos talleres
- **Dado** un coche con VIN en el taller A
- **Cuando** el taller B da de alta otro con ese VIN
- **Entonces** responde 201, sin ningún aviso.

### AC-108 — VIN de un coche archivado
- **Dado** un coche archivado con VIN
- **Cuando** el mismo taller da de alta otro con ese VIN
- **Entonces** responde 409, dice que está archivado y devuelve su identificador.

### AC-109 — Datos repetidos que sí se admiten
- **Dado** un coche con alias y matrícula
- **Cuando** el taller da de alta otro con los mismos
- **Entonces** responde 201.
- **Y** varios coches pueden no tener VIN.

### AC-110 — Repetir un cambio ya hecho
- **Dado** un modelo o un coche
- **Cuando** se le envían los datos que ya tiene
- **Entonces** responde 200 y `audit_log` no guarda nada.

### AC-111 — Dos altas a la vez
- **Dado** dos peticiones simultáneas con el mismo modelo, o con el mismo VIN en un taller
- **Cuando** se atienden
- **Entonces** una responde 201, la otra 409, y existe uno solo.

### AC-112 — Listas por páginas
- **Dado** varios modelos con la misma marca y nombre, y varios coches con el mismo alias
- **Cuando** se piden en páginas seguidas
- **Entonces** al juntarlas salen todos, sin repetir ninguno.

### AC-113 — Año fuera del modelo
- **Dado** un modelo de 1999 a 2002
- **Cuando** se da de alta un coche de 2003
- **Entonces** responde 201.

### AC-114 — Búsqueda con símbolos
- **Dado** varios modelos
- **Cuando** se busca «%», «_» o unas comillas
- **Entonces** responde 200: se tratan como signos, no como comodines.

### AC-115 — Foto girada
- **Dado** una foto guardada en vertical, que indica que hay que girarla y queda en 4:3
- **Cuando** se pone de portada
- **Entonces** se admite, y se recibe derecha.

### AC-116 — Proporción casi exacta y foto pequeña
- **Dado** una foto de 4.000 × 2.992 y otra de 400 × 300 píxeles
- **Cuando** se ponen de portada
- **Entonces** la primera queda en 1.200 × 900, sin deformarse, y la segunda en 400 × 300.

### AC-117 — Colores
- **Dado** una foto en blanco y negro, otra en CMYK y otra con el perfil de color de un móvil
- **Cuando** se ponen de portada
- **Entonces** las tres se ven con sus colores.

### AC-118 — Dos cambios de foto a la vez
- **Dado** un coche con foto
- **Cuando** dos personas la cambian a la vez
- **Entonces** queda una de las dos, y en el disco no sobra ninguna.

### AC-119 — Quitar una foto que no hay
- **Dado** un coche sin foto
- **Cuando** se quita
- **Entonces** responde 204 y no cambia nada.

## Casos de error

### AC-201 — Rol insuficiente
- **Dado** una cuenta `user` y otra `owner`
- **Cuando** intentan corregir o borrar un modelo, incluso uno que han creado
- **Entonces** responde 403 `permission_denied` y no cambia nada.

### AC-202 — Aislamiento entre talleres
- **Dado** dos talleres con coches del mismo modelo
- **Cuando** uno lista, filtra por modelo, consulta, modifica o archiva
- **Entonces** solo alcanza a los suyos. Un coche del otro responde 404, igual que uno que no
  existe, y no cambia.
- **Y** tampoco los alcanza el `admin` desde el suyo.

### AC-203 — El taller no se elige
- **Dado** una sesión
- **Cuando** envía `workshop_id` al dar de alta o modificar un coche
- **Entonces** responde 422 y no cambia nada.

### AC-204 — Borrar un modelo con coches
- **Dado** un modelo con un coche, activo o archivado
- **Cuando** el `admin` lo borra sin indicar otro
- **Entonces** responde 409, sin decir cuántos hay ni de quién, y no cambia nada.
- **Y** si el sustituto no existe o es él mismo, responde 422.

### AC-205 — Modelo no válido
- **Dado** un modelo nuevo o uno que se corrige
- **Cuando** incumple una validación de la spec: años al revés o fuera de rango, sin
  motorización, eléctrico con cilindrada, o textos vacíos, largos o solo con signos
- **Entonces** responde 422 y nombra el campo.

### AC-206 — Coche no válido
- **Dado** un coche nuevo o uno que se modifica
- **Cuando** incumple una validación de la spec: VIN de 16 caracteres o con I, O o Q, matrícula
  solo con signos, kilómetros negativos, sin alias, o notas demasiado largas
- **Entonces** responde 422, nombra el campo y no repite lo escrito.

### AC-207 — Modelo inexistente
- **Dado** un identificador que no es de ningún modelo
- **Cuando** se consulta, se corrige o se borra
- **Entonces** responde 404.
- **Y** si es el modelo que se elige para un coche, responde 422.

### AC-208 — Cambio sin decir cuál
- **Dado** un modelo y un coche
- **Cuando** se envía un cambio sin ningún campo, o con `null` en uno obligatorio
- **Entonces** responde 422 y no cambia nada.

### AC-209 — La acción y su anotación van juntas
- **Dado** un fallo al escribir en `audit_log`
- **Cuando** se crea, se corrige o se borra un modelo, también con sustituto
- **Entonces** responde 500 y no cambia nada, tampoco los coches.

### AC-210 — Qué se anota
- **Dado** un modelo que se crea, se corrige y se borra
- **Cuando** se consulta `audit_log`
- **Entonces** hay una anotación por acción, con quién, cuál y cuándo, y ninguna lleva taller.

### AC-211 — Nada privado en los registros
- **Dado** un coche con matrícula, VIN, alias y notas
- **Cuando** se da de alta, se modifica, se provoca un VIN repetido y falla la base de datos
- **Entonces** ninguno de esos datos aparece en los registros ni en `audit_log`.

### AC-212 — Coche que no se puede eliminar
- **Dado** varios coches
- **Cuando** un `user` intenta eliminar uno archivado, o el `owner` uno activo, uno de otro
  taller o uno que no existe
- **Entonces** responde 403, 409, 404 y 404, y no cambia nada.
- **Y** tampoco puede el `admin` con uno de otro taller: responde 404.

### AC-213 — La eliminación y su anotación van juntas
- **Dado** un coche archivado y un fallo al escribir en `audit_log`
- **Cuando** el `owner` lo elimina
- **Entonces** responde 500 y el coche sigue existiendo.

### AC-214 — Borrar un modelo con documentos
- **Dado** un modelo sin coches y con un documento, aunque sea privado de otro taller
- **Cuando** el `admin` lo borra sin indicar otro
- **Entonces** responde 409, sin decir cuántos hay ni de quién, y no cambia nada.

### AC-215 — Los documentos y el borrado van juntos
- **Dado** un modelo o un coche con documentos, y un fallo al escribir en `audit_log`
- **Cuando** se borra
- **Entonces** responde 500, y los documentos conservan sus vínculos y siguen fuera de la papelera.

### AC-216 — Foto que no se admite
- **Dado** un coche con foto
- **Cuando** se envía un cuerpo vacío, un PNG o un texto llamado JPG, un JPG cortado, uno cuadrado,
  uno en vertical o uno con un lado de 4.101 píxeles
- **Entonces** responde 422, nombra `body` y dice qué falla.
- **Y** el coche conserva la foto que tenía y en el disco no queda nada nuevo.

### AC-217 — Foto demasiado pesada
- **Dado** una foto de más de 1 MB
- **Cuando** se envía a la API, diga o no la petición cuánto ocupa
- **Entonces** responde 413 sin leerla entera, y no guarda nada.

### AC-218 — Fotos de otro taller
- **Dado** un coche con foto en otro taller
- **Cuando** un `user`, un `owner` o el `admin` la pide, la cambia o la quita, también con su
  dirección completa
- **Entonces** responde 404, igual que con un coche que no existe, y la foto sigue donde estaba.
- **Y** sin sesión responde 401.

### AC-219 — Si falla, no se pierde la foto
- **Dado** un coche con foto
- **Cuando** se cambia y falla la base de datos, o no queda espacio en el disco
- **Entonces** responde 500 o 507, se sigue viendo la foto anterior y no sobra ningún fichero.
- **Y** lo mismo si falla la anotación al eliminar el coche: conserva su foto.

### AC-220 — Foto preparada para agotar la memoria
- **Dado** un PNG, un WebP y un JPG de menos de 1 MB y más de 50 megapíxeles
- **Cuando** se envían
- **Entonces** responde 422 sin llegar a descomprimirlos.

### AC-221 — La foto no deja rastro
- **Dado** una foto de un coche con matrícula y alias
- **Cuando** se pone, se pide y se quita
- **Entonces** los registros no dicen nada de su contenido, y el nombre del fichero en el disco no
  lleva la matrícula, el alias ni el identificador del coche.

## Degradación

### AC-301 — Sin IA y sin internet
- **Dado** `LLM_ENABLED=false` y sin salida a internet
- **Cuando** se usa el módulo
- **Entonces** todo funciona con normalidad, también la lista de partida.

## Cómo se comprueba cada uno

| Criterios | Dónde |
|---|---|
| Validaciones, comparación de nombres y motorización | `backend/tests/unit/`, sin base de datos (`TEST-R003`) |
| AC-001 a AC-301 | `backend/tests/integration/`, con SQLite real y un almacén temporal |
| AC-107, AC-202, AC-203, AC-212 y AC-218 | Además, prueba de aislamiento del repositorio con dos talleres (`TEST-R010`) |

## Trazabilidad

| Regla | Criterios |
|---|---|
| `VEH-R001` | AC-002, AC-010, AC-113, AC-204, AC-207 |
| `VEH-R002` | AC-003, AC-107, AC-108, AC-109, AC-111, AC-206 |
| `VEH-R003` | AC-011, AC-102, AC-105, AC-106, AC-205 |
| `VEH-R004` | AC-002, AC-003, AC-109, AC-202 |
| `VEH-R005` | AC-001, AC-008, AC-201 |
| `VEH-R006` | AC-011, AC-101, AC-103, AC-104, AC-111 |
| `VEH-R007` | AC-009, AC-010, AC-013, AC-204, AC-214 |
| `VEH-R008` | AC-005, AC-012, AC-108, AC-212 |
| `VEH-R009` | AC-015, AC-016, AC-017, AC-118, AC-119, AC-218, AC-219 |
| `VEH-R010` | AC-015, AC-115, AC-116, AC-117, AC-216, AC-220 |
| `DOC-R013` | AC-014 |
| `WKS-R001` a `WKS-R005` | AC-107, AC-202, AC-203, AC-204, AC-212, AC-218 |
| `API-R001` | AC-004, AC-207, AC-208 |
| `API-R003` | AC-205, AC-206 |
| `API-R004` | AC-006, AC-007, AC-112, AC-114 |
| `ARCH-R008` | AC-301 |
| `API-R005` | AC-216, AC-217 |
| `DATA-R002` | AC-206, AC-211, AC-221 |
| `DATA-R009` | AC-012, AC-110, AC-209, AC-210, AC-213, AC-215 |
