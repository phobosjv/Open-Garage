# Spec — `search`

- **Contextos:** `documents`, `vehicles` y `customers`, cada uno lo suyo (ADR-0020)
- **Épicas:** `E8`, y `E19` para el orden por fecha
- **Estado:** aprobada
- **ADRs relacionados:** 0002, 0007, 0012, 0014, 0020

## Propósito

Encontrar en segundos el documento que sirve para el coche que se tiene delante, y llegar a un coche
o a un cliente escribiendo lo que se recuerde de él.

## Alcance

- Buscar documentos por sus datos, con filtros.
- Buscar dentro de los documentos y de las anotaciones del taller, y ver en qué página está.
- Buscar dentro de un solo documento, y ver todas las páginas en las que están las palabras (E9).
- Elegir un coche o un modelo y ver qué documentos le sirven.
- Buscar coches y clientes del taller.
- Volver a crear el índice con una orden en el servidor.

## Fuera de alcance

- Pantallas. Las primeras son también de E8 y tendrán su propia especificación, después de esta.
- Explorar por categorías y el visor. Son de E9 y están en [`web`](web_spec.md).
- Buscar por significado, o describiendo un síntoma (Fase 2, ADR-0007).
- Corregir erratas (ADR-0007).
- Buscar en la papelera.
- Guardar búsquedas, o mostrar las anteriores.

## Cómo se busca

Una sola caja encuentra documentos, coches y clientes, cada uno en su grupo. Lo decidió el
propietario el 2026-12-24.

**En los documentos** se busca en dos pasos:

1. **Por sus datos.** Es lo normal. Cada palabra tiene que estar en alguno de estos sitios: el
   título, la descripción, el tipo, la categoría o las que tiene por encima, sus marcas, la marca, el
   nombre o el código de motor de sus modelos y de los coches del taller a los que está vinculado, el
   alias de esos coches y, si es del taller, el nombre original del fichero.
2. **También dentro.** Se añade el texto de cada página y las anotaciones del taller. Lo pide la
   persona. Si el primer paso no encuentra nada, se le dice cuántos encontraría así.

En el segundo paso, cada palabra puede estar **en la página o en los datos del documento**. Así,
«par culata Ibiza» encuentra la página del manual que habla del par de la culata, aunque en esa
página no ponga «Ibiza».

## Qué sirve para un coche

Al elegir un coche salen, en este orden y cada uno con su etiqueta:

| Orden | Etiqueta | Qué documentos |
|---|---|---|
| 1 | De este coche | Los vinculados al coche |
| 2 | De su modelo | Los vinculados a su modelo exacto, con el mismo motor |
| 3 | Mismo modelo, otro motor | Los vinculados a un modelo del mismo tipo, marca y nombre, con algún año en común |
| 4 | General | Los generales, y los de su marca (`DOC-R002`) |

Un documento sale una sola vez, con la primera etiqueta que le corresponda. Lo que no está en ningún
grupo no sale, aunque se encuentra sin elegir coche. Los grupos 3 y 4 los decidió el propietario el
2026-12-24, y el 4 lo cambió el 2026-12-26: hasta entonces era general todo lo que no tenía modelo
ni coche. Al elegir un modelo en vez de un coche es igual, sin el grupo 1, y la marca es la del
modelo.

## Quién puede hacer qué

| Acción | `user` | `owner` | `admin` |
|---|---|---|---|
| Buscar en lo que ve su taller | Sí | Sí | Sí |
| Buscar en lo privado de otro taller | No | No | No |

El índice se vuelve a crear con una orden en el servidor, no desde la web.

## Reglas de negocio

| ID | Regla |
|---|---|
| `SEA-R001` | Se buscan los documentos del taller y los compartidos, los coches del taller y los clientes del taller. Nada más, tampoco para el `admin`. |
| `SEA-R002` | Tienen que estar todas las palabras. No se buscan documentos «parecidos». |
| `SEA-R003` | Se busca primero en los datos del documento. Dentro del texto, solo si se pide. |
| `SEA-R004` | Si en los datos no hay nada, se dice cuántos documentos saldrían buscando también dentro. |
| `SEA-R005` | No cuentan las mayúsculas, las tildes ni los signos, y el singular y el plural son lo mismo. |
| `SEA-R006` | Lo que se busca no se guarda, no aparece en los registros y no va en la dirección de la página. |
| `SEA-R007` | Una anotación solo la encuentra el taller que la escribió, también si es de un documento compartido. |
| `SEA-R008` | Al buscar para un coche salen los suyos, los de su modelo, los del mismo modelo con otro motor y los generales, con los de su marca, en ese orden y con su etiqueta. |
| `SEA-R009` | Lo que está en la papelera no se encuentra. Un coche archivado sí, detrás de los demás. |
| `SEA-R010` | El índice siempre coincide con lo guardado, y se puede volver a crear entero. |
| `SEA-R011` | Al buscar para un coche sin palabras, dentro de cada grupo van del más nuevo al más antiguo: por la fecha del documento o, si no la tiene, por cuándo se subió. |

Aclaraciones:

- **`SEA-R001`.** De un documento compartido por otro taller no se busca por el nombre original del
  fichero: ese taller no lo muestra a nadie.
- **`SEA-R003`.** Es la «búsqueda estricta por defecto» de ADR-0007.
- **`SEA-R006`.** Se busca por matrículas y por nombres de clientes. Quedarían en el historial del
  navegador, que en un ordenador del taller ve cualquiera.
- **`SEA-R010`.** Un documento se encuentra por sus datos desde que se sube (`DOC-R004`), y por su
  contenido, según se va preparando.
- **`SEA-R011`.** Es la lista de la ficha de un coche, y la de «Ver los N documentos». Lo decidió el
  propietario el 2026-12-30, con las fechas de [`documents`](documents_spec.md) (`DOC-R017`): una
  factura de 2019 subida hoy va detrás de una de este año. Con palabras, o sin coche, el orden no
  cambia.

## Las palabras

Pensadas para lo que se escribe en un taller:

| Qué | Cómo cuenta | Ejemplo |
|---|---|---|
| Mayúsculas, tildes y eñes | Igual | «presion» encuentra «Presión» |
| Singular y plural | Igual | «par» encuentra «pares», y «luces», «luz» |
| Cuatro letras o números, o más | También lo que empieza así | «inyec» encuentra «inyección» |
| Tres letras o números, o menos | Solo enteras | «par» no encuentra «para» |
| Letras y números juntos | Igual juntos, separados o con un signo | «5W30» encuentra «5W-30» y «5W 30» |
| Signos de imprenta: ª, º, ² y ³ | Como la letra o el número que se escribe en su lugar | «cm3» encuentra «cm³», y «3a», «3ª» |
| Artículos, preposiciones y «y», «o» | No cuentan, salvo que no haya nada más | «par de la culata» busca «par» y «culata» |

No cuentan: a, al, con, de, del, el, en, la, las, lo, los, o, para, por, que, se, un, una, y.

**Límites conocidos:**

- Una referencia se encuentra escrita como en el documento. Si allí pone «06A 905 161 B», no la
  encuentra «06A905161B».
- Lo que se escribe con espacios cuenta como palabras distintas: «5W 30» no encuentra «5W30».

**En los coches y los clientes** basta con que cada palabra esté contenida en alguno de sus datos,
igual que al buscar un modelo: cuatro cifras encuentran la matrícula.

| Qué | Dónde se busca |
|---|---|
| Coche | Alias, matrícula, VIN, marca, nombre y código de motor de su modelo, y notas |
| Cliente | Nombre, teléfono y notas |

Las notas cuentan porque ahí se apunta el bastidor de los coches antiguos (`VEH-R002`).

## En qué orden salen

- **Documentos por sus datos.** Primero los que tienen todas las palabras en el título. Después, del
  más reciente al más antiguo.
- **Documentos buscando también dentro.** Primero los que ya salían por sus datos. Después, los que
  tienen las palabras en una anotación del taller, porque alguien la escribió a propósito. Al final,
  los que las tienen en una página. En los dos casos, delante los que más tratan de ellas.
- **De cada documento** se enseñan los tres mejores sitios, con las anotaciones delante.
- **Al buscar en uno solo** salen todos, por orden de página. Delante, lo que no tiene ninguna; en la misma
  página, primero la anotación.
- **Con un coche o un modelo elegido**, manda la etiqueta, y dentro de cada una, lo anterior. Con un
  coche y sin palabras, lo de `SEA-R011`.
- **Coches.** Primero los activos, y por alias. **Clientes**, por nombre.

## Invariantes

- La misma búsqueda, hecha por dos talleres, solo coincide en lo compartido.
- Todo lo que sale en una búsqueda se puede abrir en ese momento por quien la hace.
- Buscar no cambia nada.

## Casos particulares

- **Solo filtros, sin palabras.** Salen todos los que los cumplen.
- **Solo signos.** Se rechaza: sin palabras saldría todo.
- **Documento sin preparar, o que ha fallado.** Se encuentra por sus datos y por sus anotaciones.
- **Texto leído con OCR.** Se busca igual. Puede tener errores de lectura.
- **Varias palabras en páginas distintas.** No basta: tienen que estar en la misma página, salvo las
  que ya estén en los datos.
- **Foto o TXT.** No tienen páginas, así que no se dice ninguna.
- **Word o Excel.** La página es la de su versión en PDF, que es la que se ve.
- **Documento compartido que solo está vinculado a coches de otro taller.** No sale en ningún coche de
  los demás. No revela nada: para ellos es igual que uno sin nada, que tampoco sale (`WKS-R004`).
- **Coche elegido que no existe o es de otro taller.** No sale nada (`WKS-R004`).
- **Filtro por año.** Solo salen documentos vinculados a algún modelo que se fabricaba ese año.

## Validaciones

Todo lo que no se cumpla responde `validation_error`.

| Campo | Obligatorio | Regla |
|---|---|---|
| Texto | En coches y clientes, sí. En documentos, no | De 1 a 200 caracteres, con alguna letra o número, y 10 palabras como mucho |
| Coche o modelo | No | Uno de los dos, no ambos |
| Año | No | De 1950 al año que viene |
| Categoría, tipo, solo propios, solo compartidos | No | Como en la lista de documentos |

## Errores esperados

| Código | Cuándo | Qué ve el usuario |
|---|---|---|
| `validation_error` | El texto no tiene ninguna letra ni número | «Escribe alguna letra o número» |
| `validation_error` | Más de 200 caracteres | «La búsqueda no puede pasar de 200 caracteres» |
| `validation_error` | Más de 10 palabras | «Usa 10 palabras como mucho» |
| `validation_error` | Un coche y un modelo a la vez | «Elige un coche o un modelo, no los dos» |

Ningún mensaje repite lo que se ha buscado (`DATA-R002`).

No encontrar nada no es un error: la lista va vacía.

## Privacidad

- No se guarda quién busca ni qué busca. Tampoco sale a una IA externa.
- El resultado incluye un trozo del texto de la página. Lo ven los mismos que ven el documento.
- No se devuelve ninguna puntuación: se calcula con todo el índice, también con lo que ese taller no
  ve.
- Al eliminar una anotación, su índice olvida las palabras en ese momento. Al eliminar un documento,
  alguna palabra suelta puede tardar en desaparecer del fichero de la base de datos (ADR-0020).

## Rendimiento

Con 100.000 páginas indexadas, una búsqueda tarda menos de 1 segundo en el servidor. Medido el
2026-12-24 con el tope de memoria de la API, 320 MB, buscando también dentro:

| Qué se busca | Segundos |
|---|---|
| Una palabra que solo está en una página | 0,1 |
| Una que está en casi todas | 0,3 |
| Cuatro que están en casi todas | 0,9 |

Buscar en un solo documento, con ese mismo archivo, tarda 0,35 segundos como mucho, aunque tenga 5.000
páginas (medido el 2026-12-25).

La primera después de arrancar el servidor puede tardar 2 segundos: tiene que leer el índice del disco.

El índice ocupa en el disco algo más que el propio texto, unos 3 KB por página.

## Dependencias

- Depende de E2 (la sesión), E3 (las categorías), E4 (modelos y coches), E18 (clientes), E5
  (documentos y anotaciones) y E7 (el texto).
- `documents` pregunta a `taxonomy` y a `vehicles` qué categorías y qué modelos nombran las palabras,
  y qué modelos corresponden a un coche, a través de puertos que une `container.py` (`ARCH-R002`).
- No emite eventos ni atiende ninguno: el índice lo mantiene la base de datos (ADR-0020).

## Pendiente para otros módulos

- **Pantallas de E8.** La caja única, las etiquetas y el aviso de `SEA-R004`. Lo que se busca no va en
  la dirección de la página. Decidir cuándo se ofrece reintentar un documento al que le falta texto.
- **E9.** Abrir el documento por la página encontrada, y recorrer las demás en las que están las
  palabras. Está en [`web`](web_spec.md).
- **E11.** Volver a crear el índice después de restaurar una copia de seguridad.
- **Fase 2.** La búsqueda por significado, sobre los mismos trozos de texto.

## Preguntas abiertas

- Ninguna.
