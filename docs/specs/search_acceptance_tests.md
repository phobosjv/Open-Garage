# Criterios de aceptación — `search`

> Fuente de verdad de los tests (`TEST-R002`). Se escriben antes del código y no se
> modifican para que pasen (`TEST-R001`).

Todos los documentos, coches y clientes de prueba son inventados.

## Camino feliz

### AC-001 — Por los datos del documento
- **Dado** un manual titulado «Sistema de frenos», de la categoría «Discos y pastillas», vinculado a
  un modelo SEAT
- **Cuando** se busca «frenos», «manual frenos», «pastillas seat» o una palabra de su descripción
- **Entonces** sale en las cuatro, sin `matches`.
- **Y** con «frenos renault» no sale.

### AC-002 — Por la categoría de arriba
- **Dado** un documento de «Discos y pastillas», que cuelga de «Frenos»
- **Cuando** se busca una palabra que solo está en el nombre de la categoría de arriba
- **Entonces** sale.

### AC-003 — Dentro del documento
- **Dado** un documento de tres páginas con «par de apriete» solo en la segunda
- **Cuando** se busca con `in_text`
- **Entonces** sale, con `match_count` 1, la página 2 y un trozo en el que están marcadas las palabras.
- **Y** los trozos seguidos forman un texto que está en esa página.

### AC-004 — No hay nada en los datos
- **Dado** dos documentos con una palabra que solo está en su texto
- **Cuando** se busca sin `in_text`
- **Entonces** la colección va vacía e `inside_total` es 2.
- **Y** si hay algún resultado, o si ya se busca con `in_text`, es `null`.

### AC-005 — Palabras repartidas entre la página y los datos
- **Dado** un documento vinculado a un modelo «Ibiza», con «par» y «culata» en una página que no
  nombra el coche
- **Cuando** se busca «par culata ibiza» con `in_text`
- **Entonces** sale, con esa página.

### AC-006 — En las anotaciones
- **Dado** una anotación del taller en la página 42 de un documento
- **Cuando** se busca una palabra suya con `in_text`
- **Entonces** sale el documento, con una coincidencia `annotation` y la página 42.
- **Y** al modificarla deja de encontrarse por lo que decía antes, y al borrarla, por nada.

### AC-007 — Lo que sirve para un coche
- **Dado** un coche y cinco documentos: suyo, de su modelo, del mismo modelo con otro motor, general y
  de otro modelo
- **Cuando** se busca eligiendo ese coche
- **Entonces** salen los cuatro primeros, en ese orden, con `fit` `vehicle`, `model`, `other_engine` y
  `general`.
- **Y** eligiendo su modelo salen los mismos, y el primero solo si también es de ese modelo.

### AC-008 — Un coche por lo que se recuerde
- **Dado** un coche con alias, matrícula, VIN y un bastidor corto apuntado en las notas
- **Cuando** se busca por parte del alias, por cuatro cifras de la matrícula, por el final del VIN, por
  la marca o por el bastidor
- **Entonces** sale en todas.

### AC-009 — Un cliente por lo que se recuerde
- **Dado** un cliente con nombre, teléfono y notas
- **Cuando** se busca por parte del nombre sin tildes o por el teléfono con espacios
- **Entonces** sale en las dos.

### AC-010 — Filtros
- **Dado** documentos de varias categorías, tipos, años, propios y compartidos
- **Cuando** se combinan los filtros, con palabras y sin ellas
- **Entonces** solo salen los que los cumplen todos.
- **Y** la categoría incluye sus subcategorías.

### AC-014 — Lo de un coche, por su fecha
- **Dado** un coche con tres documentos suyos: uno con fecha de hace dos años subido hoy, otro sin
  fecha subido ayer y otro con fecha de hace un mes subido hace una semana; y dos generales, uno con
  fecha de hace un año y otro sin fecha subido hace un mes
- **Cuando** se busca eligiendo ese coche, sin palabras
- **Entonces** salen el de ayer, el de hace un mes y el de hace dos años, y después los dos generales,
  primero el subido hace un mes.
- **Y** con una palabra que está en los cinco títulos, salen como siempre: los tres del coche del
  subido más reciente al más antiguo, y después los generales.
- **Y** sin elegir coche, solo con un filtro, también como siempre.

### AC-011 — Lo que ya había
- **Dado** documentos con texto y anotaciones guardados antes de la migración 0011
- **Cuando** se actualiza
- **Entonces** se encuentran sin hacer nada.

### AC-012 — Volver a crear el índice
- **Dado** un índice vaciado a propósito
- **Cuando** se ejecuta la orden
- **Entonces** las mismas búsquedas dan lo mismo que antes de vaciarlo.

### AC-013 — Generales y de su marca
- **Dado** un Suzuki, y cuatro documentos: general, de la marca Suzuki, de la marca Mercedes y sin nada
- **Cuando** se busca eligiendo ese coche
- **Entonces** salen los dos primeros, con `fit` `general`, y no los otros dos.
- **Y** sin elegir coche salen los cuatro, y buscando «suzuki», el de esa marca.
- **Y** compartidos, otro taller que elige un Mercedes suyo ve el general y el de Mercedes.

## Casos límite

### AC-101 — Cómo cuentan las palabras
- **Cuando** se buscan los pares de la tabla de la especificación
- **Entonces** «presion» encuentra «Presión»; «par», «pares»; «luces», «luz»; «inyec», «inyección»; y
  «5W30», «5W-30» y «5W 30».
- **Y** «par» no encuentra «para», ni «gas» encuentra «gasto».

### AC-102 — Palabras que no cuentan
- **Dado** un documento titulado «Par apriete culata»
- **Cuando** se busca «el par de apriete de la culata»
- **Entonces** sale.
- **Y** si solo se busca «de la», se buscan esas dos palabras.

### AC-103 — Lo que se escribe no se toma por una orden
- **Cuando** se buscan comillas, asteriscos, paréntesis, `AND`, `NEAR`, dos puntos o guiones mezclados
  con palabras
- **Entonces** responde 200, y cuentan solo las palabras.

### AC-104 — Orden
- **Dado** documentos con la palabra en el título, solo en la descripción, una vez dentro y muchas
  veces dentro
- **Cuando** se busca con `in_text`
- **Entonces** salen en ese orden, con el que la repite delante del que la nombra una vez.

### AC-105 — Varias páginas
- **Dado** un documento con la palabra en diez páginas
- **Cuando** se busca con `in_text`
- **Entonces** sale una sola vez, con `match_count` 10 y tres páginas en `matches`.

### AC-106 — Cada palabra en una página distinta
- **Dado** un documento con «par» en una página y «culata» en otra, y ninguna en sus datos
- **Cuando** se busca «par culata» con `in_text`
- **Entonces** no sale.

### AC-107 — Lo que no tiene páginas
- **Dado** una foto y un TXT con texto
- **Cuando** se encuentran por su contenido
- **Entonces** `page` es `null`.

### AC-108 — Mientras se prepara
- **Dado** un documento recién subido
- **Cuando** se busca antes de prepararlo, con una página leída y al terminar
- **Entonces** se encuentra por sus datos desde el principio, y por su texto según se lee.

### AC-109 — Papelera
- **Dado** un documento encontrado por su texto y por una anotación
- **Cuando** va a la papelera
- **Entonces** no sale en ninguna búsqueda, y vuelve a salir al recuperarlo.

### AC-110 — Eliminado
- **Dado** un documento eliminado para siempre
- **Cuando** se mira el índice
- **Entonces** no queda ninguna entrada suya ni de sus anotaciones.

### AC-111 — Cambiar los datos
- **Dado** un documento
- **Cuando** se corrige su título, el `admin` cambia el nombre de su categoría o corrige su modelo
- **Entonces** se encuentra por lo nuevo y no por lo anterior.

### AC-112 — Un documento con varios vínculos
- **Dado** un documento vinculado al coche, a su modelo y a otro motor
- **Cuando** se elige ese coche
- **Entonces** sale una sola vez, con `fit` `vehicle`.

### AC-113 — Otra generación
- **Dado** dos modelos con la misma marca y nombre, de años que no coinciden
- **Cuando** se elige un coche del primero
- **Entonces** los documentos del segundo no salen.

### AC-114 — Coche archivado
- **Dado** un coche archivado y otro activo con la misma palabra en el alias
- **Cuando** se busca
- **Entonces** salen los dos, primero el activo.

### AC-115 — Texto que parece HTML
- **Dado** un documento cuyo texto contiene `<script>`
- **Cuando** se encuentra por una palabra cercana
- **Entonces** el trozo lo devuelve tal cual, como texto, y las marcas van solo en `is_match`.

## Casos de error

### AC-116 — Dentro de un solo documento
- **Dado** un documento con dos palabras en cinco de sus páginas, una de ellas leída con OCR, y en una
  anotación del taller sin página
- **Cuando** se buscan dentro de él
- **Entonces** salen las seis coincidencias: primero la anotación y después las páginas, en orden, cada
  una con su trozo y las palabras marcadas.
- **Y** el total es el `match_count` que da la búsqueda general con `in_text`.
- **Y** si una de las palabras está en su título, basta con que la página lleve la otra.

### AC-201 — Lo privado de otro taller
- **Dado** dos talleres, cada uno con documentos, anotaciones, coches y clientes que llevan una misma
  palabra
- **Cuando** cada uno la busca, con todos los filtros y con el rol `admin`
- **Entonces** solo encuentra lo suyo y lo compartido. Tampoco `total`, `match_count` ni
  `inside_total` cuentan lo del otro.

### AC-202 — Documento compartido por otro taller
- **Dado** un documento compartido, con un nombre de fichero, anotaciones y coches de su taller
- **Cuando** otro taller lo busca por esos datos
- **Entonces** no lo encuentra por ninguno de ellos, pero sí por su título, su modelo y su texto.
- **Y** al dejar de compartirlo, deja de encontrarlo.

### AC-203 — Vínculos que no se ven
- **Dado** un documento compartido que solo está vinculado a un coche de su taller
- **Cuando** otro taller elige un coche suyo
- **Entonces** no le sale, igual que uno sin nada.
- **Y** sin elegir coche, lo encuentra.

### AC-204 — Coche o modelo que no sirve
- **Dado** un coche de otro taller, y otro que no existe
- **Cuando** se elige cualquiera de los dos
- **Entonces** las respuestas son iguales y van vacías.

### AC-205 — Búsquedas que no valen
- **Cuando** se envía un texto solo con signos, de más de 200 caracteres o de más de 10 palabras, un
  coche y un modelo a la vez, o un campo que no existe
- **Entonces** responde 422, dice qué campo es y no repite lo que se ha buscado.

### AC-206 — Sin sesión
- **Cuando** se llama a cualquiera de las tres rutas sin sesión
- **Entonces** responde 401.

### AC-207 — Nada en los registros
- **Dado** una búsqueda con una palabra inventada, y otra que falla
- **Cuando** se miran los registros, `audit_log` y los mensajes de error
- **Entonces** la palabra no aparece.

### AC-208 — Un fallo al guardar no deja restos
- **Dado** un cambio en un documento que falla después de guardar su texto
- **Cuando** se busca por ese texto
- **Entonces** no sale, y el índice coincide con lo guardado.

## Degradación

### AC-209 — Dentro de un documento ajeno
- **Dado** un documento privado de otro taller, y uno que ese taller comparte y ha anotado
- **Cuando** se busca dentro de cada uno
- **Entonces** el primero responde `not_found`, igual que si no existiera.
- **Y** en el segundo salen sus páginas, pero no las anotaciones del otro taller.
- **Y** lo que se busca no aparece en los registros.

### AC-301 — Sin conexión y sin IA
- **Dado** `LLM_ENABLED=false` y sin internet
- **Cuando** se busca
- **Entonces** todo funciona igual.

## Comprobaciones en el servidor

### AC-401 — Un archivo grande
- **Dado** 100.000 páginas inventadas y la API con 320 MB
- **Cuando** se buscan una palabra rara, una que está en casi todas y cuatro muy frecuentes, con un
  coche elegido y sin él
- **Entonces** cada búsqueda tarda menos de 1 segundo.

### AC-402 — Guardar un documento enorme
- **Dado** el mismo archivo
- **Cuando** se guarda un documento con 20 MB de texto y, mientras tanto, otra persona sube uno
- **Entonces** los dos se guardan: la espera no llega a los 10 segundos.

## Cómo se comprueba cada uno

| Criterios | Dónde |
|---|---|
| AC-101, AC-102 y AC-103, las palabras | `backend/tests/unit/`, sin base de datos (`TEST-R003`), y también contra el índice real |
| AC-001 a AC-301 | `backend/tests/integration/`, con SQLite real |
| AC-401 y AC-402 | En el servidor, con el tope de memoria puesto y datos que después se borran |

## Trazabilidad

| Regla | Criterios |
|---|---|
| `SEA-R001` | AC-201, AC-202, AC-206, AC-209 |
| `SEA-R002` | AC-001, AC-005, AC-106 |
| `SEA-R003` | AC-001, AC-003, AC-006 |
| `SEA-R004` | AC-004 |
| `SEA-R005` | AC-101, AC-102, AC-103 |
| `SEA-R006` | AC-205, AC-207, AC-209 |
| `SEA-R007` | AC-006, AC-201, AC-202, AC-209 |
| `SEA-R008` | AC-007, AC-013, AC-112, AC-113, AC-203 |
| `SEA-R009` | AC-109, AC-114 |
| `SEA-R010` | AC-011, AC-012, AC-108, AC-110, AC-111, AC-208 |
| `SEA-R011` | AC-014 |
| `API-R003` | AC-205 |
| `DATA-R002` | AC-207 |
| `DATA-R010` | AC-012 |
| `DOC-R004` | AC-108 |
| `DOC-R006` | AC-006, AC-202 |
| `DOC-R010` | AC-202 |
| `PERS-R002` | AC-402 |
| `PERS-R004` | AC-011 |
| `SEC-R005` | AC-206 |
| `TEST-R010` | AC-201 |
| `WKS-R002` | AC-205 |
| `WKS-R004` | AC-203, AC-204, AC-209 |
| `WKS-R006` | AC-201, AC-202 |

AC-002, AC-008, AC-009, AC-010, AC-104, AC-105, AC-107, AC-115 y AC-116 comprueban los apartados «Cómo se
busca», «Las palabras», «En qué orden salen» y «Casos particulares» de la especificación, y los
contratos. AC-301 y AC-401, sus apartados de alcance y rendimiento.
