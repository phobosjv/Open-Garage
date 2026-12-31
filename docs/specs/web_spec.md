# Spec — `web`

- **Contexto:** ninguno. Es la parte del navegador, `frontend/`, y usa la API de todos.
- **Épicas:** `E8` y `E9`, y `E19` para las fechas
- **Estado:** aprobada, con sus dos entregas
- **ADRs relacionados:** 0009, 0012, 0014, 0015, 0021, 0022, 0023

## Propósito

Que quien está en el taller, con el móvil en la mano, encuentre el documento de un coche o guarde uno
nuevo sin que nadie tenga que explicarle cómo.

## Alcance

Son tres entregas. Lo decidió el propietario el 2026-12-24.

**Primera (E8).** Lo justo para empezar a usar la aplicación:

- Entrar, salir y cambiar la contraseña.
- Buscar documentos, coches y clientes.
- Los coches: verlos, añadirlos, corregirlos, archivarlos y ponerles su foto de portada.
- Elegir el modelo de un coche, o crearlo si no está.
- Subir documentos, ver su ficha, corregir sus datos, abrirlos y descargarlos.

**Segunda (E9).** Todo lo demás que se hace en un taller:

- Leer los documentos dentro de la aplicación, por la página que se busca.
- Escribir anotaciones.
- Explorar por categorías.
- Compartir un documento y dejar de compartirlo.
- Enviar a la papelera, recuperar y eliminar para siempre.
- Los clientes: verlos, añadirlos, corregirlos, borrarlos y decir de quién es cada coche.
- Eliminar para siempre un coche archivado.

**Las fechas (E19).** Lo pidió el propietario el 2026-12-26, y lo decidió el 2026-12-30:

- Ponerle a un documento su fecha y cuándo caduca, al subirlo y al corregirlo.
- Ver la fecha en cada fila, y los documentos de un coche ordenados por ella.
- Avisar de lo que caduca: en el inicio, en la ficha del coche y en la del documento.

## Fuera de alcance

- **Tercera entrega (E11).** La administración: talleres, cuentas, categorías, modelos, tamaño máximo
  y estado del sistema.
- Usarla sin conexión con el servidor, e instalarla como una aplicación (E12).
- Subir varios ficheros a la vez.
- Subrayar o dibujar sobre una página, rellenar formularios de un PDF e imprimir desde el visor. Para
  imprimir, se abre en otra pestaña.
- Vaciar la papelera de una vez, y elegir varios documentos para hacer algo con todos.
- Otros idiomas.

## Reglas

| ID | Regla |
|---|---|
| `WEB-R001` | Quien decide si algo se puede hacer es el servidor. La web solo evita ofrecer lo que se va a rechazar. |
| `WEB-R002` | Lo que se busca se queda en la memoria de la pantalla. No va en la dirección, ni en el historial, ni se guarda en el dispositivo (`SEA-R006`). |
| `WEB-R003` | La web no pide nada a otros sitios: tampoco letras, iconos ni estadísticas. |
| `WEB-R004` | Lo que escribe una persona o contiene un documento se muestra siempre como texto, nunca como código de la página. |
| `WEB-R005` | Todo error se muestra donde ha ocurrido y dice qué hacer. Si es inesperado, lleva el identificador de la petición. |
| `WEB-R006` | Lo escrito en un formulario no se pierde porque algo falle, ni porque caduque la sesión. |
| `WEB-R007` | Al salir no queda a la vista ningún dato del taller, tampoco con el botón de volver atrás. |
| `WEB-R008` | Todo se puede usar con el dedo, con el teclado y con un lector de pantalla. |
| `WEB-R009` | Lo que no se puede deshacer se pregunta antes, y la pregunta dice qué se pierde. |
| `WEB-R010` | El visor no ejecuta nada de lo que lleva un documento, ni sigue sus enlaces a internet. |

Aclaraciones:

- **`WEB-R002`.** Al volver de un documento, los resultados siguen ahí. Si se recarga la página, no.
  Si se ha hecho otra búsqueda entre medias, cada una sigue en su sitio. El navegador tampoco apunta lo
  que se escribe en sus sugerencias ni lo manda a un corrector.
  Si se ha enviado un documento a la papelera o se ha recuperado, se piden otra vez: así, uno que ya no
  está no sigue saliendo.
  La dirección sí lleva el identificador del coche o del documento que se está viendo: no dice nada
  de él, y quien no tenga permiso no lo ve.
- **`WEB-R003`.** Sin internet, la red del taller basta (`CLAUDE.md`, objetivo 3). Y nadie de fuera se
  entera de cuándo se usa.
- **`WEB-R006`.** Si la sesión caduca a mitad de un formulario, se pide entrar encima, sin cerrarlo.
  Si entra la misma cuenta, sigue donde estaba. Si entra otra, empieza desde el inicio y no ve nada
  de lo anterior.
- **`WEB-R007`.** Límite conocido: el navegador conserva una copia de las fotos de portada que ya ha
  mostrado, como dice [`vehicles`](vehicles_spec.md).
- **`WEB-R010`.** Un PDF puede llevar código y enlaces, y cualquiera puede haberlo preparado con mala
  intención. Los enlaces a otras páginas del mismo documento sí funcionan.

## Pantallas

Pensadas para el móvil, y después para el ordenador. Lo decidió el propietario el 2026-12-24, igual
que la pantalla de inicio y los colores.

### Entrar

- Usuario y contraseña, con un botón para ver lo que se escribe.
- Si la contraseña es temporal, lo siguiente es elegir una nueva, y no se puede ir a otro sitio. No
  se vuelve a pedir la temporal si se acaba de escribir.
- Después se va a la página que se quería abrir, o al inicio.

### Inicio

- Arriba, el nombre del taller, el menú y la caja de búsqueda. Debajo de ella, «Explorar por categorías».
- **Tus coches**, con su foto, su alias y su modelo. Salen los 11 primeros por alias, y a continuación
  «Añadir coche». «Todos» lleva a la lista completa.
- Un coche sin foto muestra «Poner foto» en su lugar, que lleva directamente a ponerla.
- **Caduca pronto**, entre «Explorar por categorías» y «Tus coches», solo si hay algo: lo que ya ha
  caducado y lo que caduca en los próximos 30 días (`DOC-R018`), del que caduca antes al que caduca
  después. De cada uno, su título, sus coches y «Caducó el 3 de marzo de 2027» o «Caduca el 3 de
  marzo de 2027». Salen 5, con «Ver más». Un toque lleva a su ficha.
- Abajo, siempre a mano, «Subir documento».
- En el menú: tus coches, tus clientes, explorar, la papelera, el manual de uso, cambiar la contraseña y
  salir, con el nombre de la cuenta. Quien lleva el taller o la instalación ve además lo suyo
  ([`admin`](admin_spec.md)).
- **El manual de uso** se abre en otra pestaña, en PDF. Es el mismo para todas las cuentas y no lleva nada
  de administración ni de instalación (`DOCS-R003`).

### Buscar

- Una sola caja. Busca al pulsar la lupa o la tecla de buscar del teclado, no con cada letra. La cruz
  borra lo escrito, sin buscar nada.
- **«Buscar para un coche»** muestra los del taller para elegir uno. Desde la ficha de un coche ya
  viene elegido.
- **«Buscar dentro de los documentos»** es un interruptor, apagado al empezar.
- **Sin coche elegido** salen, en este orden, los coches, los clientes y los documentos. Los dos
  primeros grupos enseñan tres y «Ver todos», para que los documentos no queden lejos. Un coche archivado
  lo dice. En un ordenador, los coches y los clientes van a la izquierda de los documentos.
- **Con un coche elegido** solo salen documentos, con los títulos de `SEA-R008`: «De este coche», «De
  su modelo», «Mismo modelo, otro motor» y «General».
- Cada documento muestra su título, su tipo, su categoría y su fecha, si la tiene. Si las palabras
  están dentro, también hasta tres trozos del texto, con el número de página al lado y las palabras
  resaltadas. Si vienen de una anotación, lo dice.
- Un toque en el documento lleva a su ficha. En un trozo con página, lo abre por ella en el visor.
- De un cliente salen su nombre y su teléfono, con un botón para llamar. Un toque en el nombre lleva a su
  ficha.
- **«Filtrar»** permite elegir el tipo y la categoría, que incluye sus subcategorías. Solo afecta a los
  documentos. Lo elegido se ve sobre ellos, y se quita con un toque.
- Al cambiar el coche, el interruptor o el filtro se busca otra vez, con lo que haya en la caja.
- Sin palabras, busca solo si hay un coche o un filtro elegido, y solo documentos. Si no hay nada
  elegido, no hace nada.
- Si no hay nada en los datos, pero sí dentro, dice cuántos son y los muestra con un toque
  (`SEA-R004`).
- Los tres grupos llegan por separado. Si uno falla, los demás se ven, y ese dice que ha fallado.

### Coches

- La lista completa, por alias, con «Ver más» al final. Los archivados, aparte.
- **La ficha** muestra la foto, el alias, el modelo, los datos que tenga, una caja para buscar para ese
  coche y los documentos que le sirven, con los mismos títulos que la búsqueda. Dentro de cada uno van
  del más nuevo al más antiguo, por su fecha (`SEA-R011`). Salen los 10 primeros, y si hay más, un
  botón que los enseña todos en la búsqueda.
- **Lo que caduca.** Si alguno de sus documentos ha caducado o caduca pronto, la ficha lo dice encima
  de ellos, como el inicio (`DOC-R018`).
- Desde ella se corrige, se cambia o se quita la foto, se archiva y se sube un documento, que ya trae
  el coche elegido.
- Quitar la foto se pregunta antes, porque se borra para siempre (`WEB-R009`).
- Archivar no se pregunta: se hace y se ofrece «Deshacer». Uno archivado lo dice en su ficha, y se
  puede recuperar.
- **De quién es.** La ficha dice el nombre del cliente, que lleva a la suya, con un botón para llamar.
- **Eliminar para siempre** sale solo en uno archivado, y solo al responsable. Se pregunta antes, y se dice
  qué se pierde: sus datos y su foto. También que los documentos privados que solo eran suyos van a la
  papelera (`DOC-R013`).
- **El formulario** pide el alias y el modelo. Lo demás es opcional y va debajo.
- **El cliente** es uno de los opcionales. Se elige de la lista, se crea ahí mismo o se quita.
- **El modelo** se busca escribiendo marca, nombre o motor. Si no está, se crea ahí mismo, con las
  marcas que ya existen como sugerencia, y se recuerda que lo verán todos los talleres
  (`DATA-R013`). Si resulta que ya existía, se ofrece usarlo.

### Foto de portada

Es lo que se acordó en [`vehicles`](vehicles_spec.md):

- Se elige una foto o se hace con la cámara. Son dos botones, porque en algunos móviles uno solo abre
  la galería sin ofrecer la cámara. El de la cámara solo sale en pantallas táctiles.
- Si no tiene la proporción 4:3, se encuadra con un marco fijo: se mueve con el dedo y se amplía con
  dos dedos o con la barra. También con las flechas del teclado.
- Antes de guardar se ve cómo queda, y desde ahí se puede encuadrar o elegir otra. También si ya era
  4:3, por si se quiere ampliar.
- Al cambiarla se avisa de que la de ahora se borra. Una foto elegida y sin guardar no se pierde sin
  preguntar: la que se hace desde la web no queda en la galería del móvil.
- Se reduce en el propio dispositivo a 1.200 × 900 píxeles como mucho. Lo que se envía es una imagen
  nueva, sin la ubicación.

### Subir un documento

- Lo primero es elegir el fichero, o hacer una foto en las pantallas táctiles. El título sale de su
  nombre, sin guiones ni extensión. Si es el que pone la cámara, WhatsApp o una captura de pantalla,
  como «IMG_2041», se deja vacío.
- **Qué es** y **de qué trata** son obligatorios. En una foto, lo primero ya viene como «Foto».
- **Para qué coches sirve** es obligatorio (`DOC-R002`). Se marca «Todos los coches», o se añaden
  marcas, modelos y coches con tres botones: «Añadir marca», «Añadir modelo» y «Añadir coche». Al
  marcar «Todos los coches» se quitan las marcas y los modelos. Desde la ficha de un coche, ese ya
  viene elegido.
- La descripción se escribe después, al corregir: así, subir uno es rápido.
- **«Fecha del documento»** y **«Caduca el»** son opcionales y van al final, con el calendario del
  dispositivo. Bajo la segunda: «Cuándo vence, o cuándo toca la siguiente: la próxima ITV, la próxima
  revisión» (`DOC-R017`).
- Avisa antes de enviar si el fichero es demasiado grande o de un tipo que no se admite.
- Se puede elegir otro fichero sin perder lo demás. Lo que se propuso para el anterior cambia, y lo que
  haya escrito la persona, no.
- Mientras se envía muestra cuánto lleva, y se puede cancelar. Hay que dejar la página abierta: si se
  intenta cerrar, avisa.
- Si el taller ya lo tenía, o está compartido, ofrece verlo y, si se había elegido un coche o un
  modelo, vincularlo. Si está en la papelera, recuperarlo. No ofrece subirlo otra vez.

### La ficha de un documento

- Título, tipo, categoría, descripción, para qué sirve, su fecha y cuándo caduca si las tiene, tamaño,
  cuándo se subió y quién lo ve.
- Si ha caducado o caduca pronto, lo dice arriba: «Caducó el 3 de marzo de 2027» o «Caduca el 3 de
  marzo de 2027» (`DOC-R018`). Si otro lo tapa, o es de otro taller, solo enseña la fecha (`DOC-R019`).
- **Abrir** lleva al visor. **Descargar** baja el original. Word y Excel se abren en su versión en PDF, y
  mientras no exista solo se pueden descargar. Un TXT lo muestra el navegador, en otra pestaña.
- Dice cómo va la preparación, y se actualiza sola hasta que termina. Los textos están más abajo.
- Se corrigen el título, el tipo, la categoría, la descripción, las dos fechas y para qué coches sirve,
  que al cambiarlo no se puede dejar sin nada. En uno compartido por otro taller, solo los coches
  propios, y el botón se llama «Elegir mis coches».
- Al corregir uno compartido se recuerda que lo ven todos los talleres (`DATA-R013`).
- En «Más opciones» están compartirlo y enviarlo a la papelera, si es del taller.
- Si está en la papelera, lo dice, y se puede hacer lo mismo que desde ella.
- Debajo de sus datos salen sus anotaciones.

### El visor

Muestra los PDF, los Word y Excel en su versión en PDF, y las fotos (ADR-0023).

- Ocupa toda la pantalla. Arriba, volver, el título, «Buscar en este documento», las anotaciones, con
  cuántas hay, y más opciones. Abajo, la página en la que se está y cuántas son.
- Las páginas van seguidas y se pasan deslizando. Un toque en el número permite escribir a cuál ir.
- Se amplía con dos dedos, con un doble toque o con los botones, y también con el teclado. Al empezar, la
  página ocupa todo el ancho. En una pantalla grande, sin pasar de un cuarto más de su tamaño real.
- Si se llega desde una búsqueda, se abre por la página encontrada, con las palabras en amarillo. También
  están marcadas en las demás páginas. En una escaneada no se puede: el visor abre por ella, pero no sabe
  en qué sitio están.
- **«Buscar en este documento»** enseña todas las páginas y anotaciones que llevan las palabras, en orden y
  con un trozo de cada una. Un toque lleva a ella. Encuentra también lo que se ha leído con OCR. Si se
  viene de una búsqueda, ya trae sus palabras.
- Al ir a un resultado, el amarillo pasa a las palabras de esa búsqueda. Al volver a abrir la ventana
  sigue lo buscado, por el último resultado tocado.
- Una anotación que no dice en qué página está sale en la lista, pero no lleva a ningún sitio.
- Si el texto del documento no se ha leído entero, lo avisa: puede estar en más páginas.
- En más opciones: el índice, solo si el PDF lo lleva; descargar el original, y abrirlo en otra pestaña.
- Un enlace a otra página del documento funciona. Uno a internet no se puede pulsar (`WEB-R010`).
- Una foto se ve en el mismo sitio, sin lo que habla de páginas.
- Mientras carga, dice cuánto lleva, y se puede salir. Si se recarga la página, sigue por donde iba.

### Anotaciones

- Las mismas en la ficha y en el visor: el texto, la página si la tiene, quién la escribió y cuándo.
- Una nueva escrita desde el visor ya trae la página que se está viendo. Se puede cambiar o quitar. En una
  foto o un TXT no se pregunta: no tienen páginas.
- Un toque en la página de una anotación lleva a ella.
- Cada persona corrige las suyas. Borrar, las suyas, y el responsable, cualquiera (`DOC-R015`). Se
  pregunta antes: no hay papelera para ellas.
- En un documento compartido se recuerda que solo las ve el taller (`DOC-R006`).
- En el visor se escriben en una ventana. Al cerrarla, lo que esté a medias se conserva: se puede ir a mirar
  otra página y seguir. Se pregunta al descartarlo y al salir del documento (`WEB-R006`).
- Si alguien borra una mientras se corrige, se dice, y lo escrito se puede guardar como una nueva.

### Compartir

Solo le sale al responsable, en «Más opciones» de la ficha de un documento de su taller.

- **Compartir** pregunta antes. Enseña qué verán los demás talleres: el título, la descripción, el tipo,
  la categoría, las fechas y para qué coches sirve, sin los coches del taller: si es para todos, sus
  marcas y sus modelos. Y recuerda que no debe llevar datos de clientes ni matrículas (`DATA-R013`). Si
  eso no llega a cargarse, no deja compartirlo a ciegas.
- Si es una foto, dice que se comparte sin la ubicación. En los demás formatos avisa de que se conservan
  los datos internos, como el autor de un PDF (`DOC-R016`).
- **Dejar de compartir** también pregunta. Los demás dejarán de verlo, pero lo que alguien ya haya
  descargado no se puede retirar.
- Si otro taller ya comparte ese mismo fichero, se dice y se ofrece verlo.

### La papelera

- Desde la ficha de un documento del taller, «Enviar a la papelera». No se pregunta: se hace y se ofrece
  «Deshacer», igual que al archivar un coche. Más tarde, su ficha dice que está en la papelera y ofrece
  «Recuperar».
- Uno compartido hay que dejar de compartirlo antes. Al responsable se le ofrece ahí mismo, las dos cosas
  de una vez; a los demás se les dice que lo pidan. Si falla a medias, se queda sin compartir y fuera de
  la papelera, la ficha lo dice así, y repetirlo termina lo que falta.
- La lista muestra los documentos que hay, del más reciente al más antiguo según cuándo se subieron, y
  cada uno se puede recuperar. Al recuperar o eliminar uno, el aviso sale en el sitio que tenía: quien va
  limpiando la lista no pierde por dónde iba.
- **Eliminar para siempre** sale solo al responsable. Pregunta antes y dice qué se pierde: el fichero, sus
  anotaciones y sus vínculos. Y que, si alguna vez se compartió, otros talleres pueden haberlo usado
  (`DOC-R012`).
- Al eliminarlo desde su ficha, se vuelve a la pantalla anterior.
- No se vacía sola, y lo dice.

### Explorar

- Muestra las diez categorías principales con cuántos documentos tiene cada una, contando los de sus
  subcategorías. Una vacía también sale.
- Al entrar en una salen sus subcategorías y, debajo, todos sus documentos, del más reciente al más
  antiguo, con «Ver más». Arriba, el camino recorrido, para volver a cualquier punto.
- **«De quién»** elige entre todos, los del taller y los compartidos. Los números cambian con ello. Sigue
  elegido al entrar en otra categoría y al volver de un documento.
- Si no hay ninguno, lo dice y ofrece subir uno, con esa categoría ya elegida. Si lo que no hay son
  compartidos, solo lo dice: lo que se sube es privado del taller (`DOC-R005`).
- **«Buscar aquí»** lleva a la búsqueda con esa categoría ya elegida como filtro.

### Clientes

- La lista, por orden alfabético, con «Ver más», un botón para llamar y «Añadir cliente». Para buscar uno
  está la caja de siempre.
- **La ficha** muestra el nombre, el teléfono, las notas y sus coches, con los archivados al final. De
  quién es un coche se dice al corregir los datos del coche.
- **El formulario** pide el nombre o alias. El teléfono y las notas son opcionales, y no hay más campos
  (`CUS-R001`).
- **Borrar** sale solo al responsable. Pregunta antes, y enseña qué coches se quedarán sin cliente y qué
  conservan ellos: la matrícula, el alias y las notas, que pueden decir de quién eran (`CUS-R006`).

## Cuándo se ofrece volver a intentarlo

Lo dejaron pendiente [`ingestion`](ingestion_spec.md) y [`search`](search_spec.md). Solo en
documentos del propio taller; en los demás sale el mismo texto, sin el botón:

| Preparación | Qué ve el usuario | ¿Reintentar? |
|---|---|---|
| Pendiente | «Preparándolo. Ya puedes abrirlo; la búsqueda por dentro llegará al terminar» | No |
| Lista, con texto | Nada | No |
| Lista, sin texto ni páginas por leer | «No tiene texto que se pueda buscar» | No |
| Lista, le falta texto | «Hay páginas que no se han podido leer. Puedes abrirlo, pero la búsqueda no encontrará lo que dicen» | Sí |
| Fallida, dañado o con contraseña | El texto de [`ingestion`](ingestion_spec.md) | No |
| Fallida, por otro motivo | El texto de [`ingestion`](ingestion_spec.md). Si el motivo no se conoce, «No se ha podido preparar. Vuelve a intentarlo» | Sí |

Un Word o un Excel pendiente no se puede abrir todavía, y lo dice: «Preparándolo. Ya puedes descargarlo;
abrirlo aquí y buscar por dentro llegará al terminar».

Si al reintentar no queda ninguna página por leer, el servidor lo devuelve igual que estaba. Entonces
dice «No se puede leer nada más de este documento» y deja de ofrecerlo.

## Aspecto

- **Colores.** Claros u oscuros, según tenga puesto el dispositivo. Salen del taller: gris de chapa,
  azul de mono de trabajo y amarillo de rotulador. El amarillo solo se usa para lo encontrado.
- **La etiqueta de llavero.** El alias de cada coche va en una etiqueta como las que cuelgan de sus
  llaves. Es lo único decorativo, y siempre significa «un coche del taller».
- **Letra.** Barlow, incluida en la aplicación (ADR-0021).
- **Cada control, según lo que hace.** El botón principal, uno por pantalla; el secundario, para
  otra acción o para el paso siguiente al terminar o fallar algo. Un atajo a otra lista es una ficha
  azul, salvo dentro de un aviso, que ya tiene ese fondo; una acción dentro de una ficha o de un
  aviso, texto azul sin subrayar. Lo que borra o quita algo va en rojo y al final, también fuera de
  un menú. Las opciones de un menú son filas enteras: las que llevan a otra pantalla terminan en ›, y
  las que quitan algo van aparte. Solo va subrayado un enlace dentro de una frase.
- **Textos.** En español, tuteando, sin nombres internos. Un botón se llama igual que lo que hace.

## Accesibilidad

Norma WCAG 2.1, nivel AA. En concreto:

- Lo que se toca mide al menos 44 × 44 píxeles.
- El contraste del texto es de 4,5 a 1 o más, en claro y en oscuro.
- Se ve siempre dónde está el teclado, y el orden es el de lectura.
- Ningún dato depende solo del color.
- La letra crece si se amplía en el dispositivo, hasta el doble, sin que se corte nada.
- Si el dispositivo pide menos movimiento, no hay animaciones.

## Validaciones

Las del servidor, que están en la especificación de cada módulo. La web solo comprueba antes de
enviar lo que ahorra una espera:

| Campo | Regla |
|---|---|
| Los obligatorios | No están vacíos |
| Fichero | Su tamaño y su extensión. El contenido lo mira el servidor |
| Contraseña nueva | 12 caracteres o más |
| Fechas | «Caduca el» no es anterior a «Fecha del documento» |

## Errores esperados

El mensaje del servidor se muestra tal cual, junto a su campo si se refiere a uno. Los que pone la
web:

| Cuándo | Qué ve el usuario |
|---|---|
| No hay conexión con el servidor | «No hay conexión con el servidor. Comprueba que estás en la red del taller o que Tailscale está activado» |
| Error inesperado | «Algo ha fallado. Si se repite, avisa a quien lleva la instalación y dale este número:» y el identificador |
| Respuesta que no viene de la aplicación | Lo mismo, sin número |
| El fichero no cabe, antes de enviarlo | «El documento supera el máximo de 200 MB», con el valor vigente |
| El fichero ha cambiado o se ha borrado después de elegirlo | «Ese fichero ha cambiado o ya no está. Elígelo otra vez» |
| La foto no se puede abrir | «Este navegador no puede abrir esa foto. Prueba con una JPG» |
| La sesión termina a mitad de algo | «Tu sesión ha terminado. Vuelve a entrar para seguir» |
| La dirección no existe | «Esta página no existe», con un enlace al inicio |
| El visor no puede mostrar un documento | «No se puede mostrar aquí. Prueba a abrirlo en otra pestaña o a descargarlo», con los dos enlaces |
| Un PDF con contraseña | «Este PDF tiene contraseña. Ábrelo en otra pestaña», con los mismos |
| Se corta la conexión en el visor | El aviso de que no hay conexión, con «Volver a intentarlo». Lo que ya se veía sigue ahí |
| Falta el propio visor, por un corte o porque se ha instalado una versión nueva | «El visor no ha llegado a cargarse. Recarga la página para volver a intentarlo», con el botón |
| Se va a una página que el documento no tiene | «Este documento tiene 60 páginas. Esta es la última» |
| Se sale de un formulario con cambios, o con una foto sin guardar | «¿Salir sin guardar?» |

## Rendimiento

- La primera vez se descargan 300 KB como mucho, con la letra incluida. Después, solo los datos.
- El visor se descarga la primera vez que se abre un documento: 700 KB como mucho.
- En un móvil corriente, un manual con texto se abre por cualquiera de sus páginas en menos de 5 segundos.
  Uno escaneado de 300 páginas, en menos de 15. No se descarga entero: solo lo que se ve.
- Desde la red del taller, el inicio se ve en menos de 2 segundos en un móvil corriente.
- No se piden fotos ni documentos que no se vayan a ver.

## Navegadores

Chrome, Edge, Firefox y Safari de los dos últimos años, en móvil y en ordenador.

## Actualizaciones

Cuando se instala una versión nueva, la web la usa la próxima vez que se abre. Nunca se recarga sola:
se perdería lo que se esté escribiendo (`WEB-R006`).

## Dependencias

- Usa la API de `identity`, `taxonomy`, `vehicles`, `customers`, `documents`, `ingestion` y `search`.
- La primera entrega no cambia ninguna. La segunda añade dos rutas: buscar dentro de un documento, en
  [`search`](search_contracts.md), y contar los de cada categoría, en
  [`documents`](documents_contracts.md).
- La segunda añade una librería, pdf.js (ADR-0023).
- Las fechas (E19) añaden dos rutas en [`documents`](documents_contracts.md), lo que caduca y el aviso
  de un documento, y cambian el orden de la ficha de un coche en [`search`](search_spec.md).
- Cambia `nginx.conf`: qué puede cargar la página y cuánto se guarda cada fichero. Está en
  [`web_contracts.md`](web_contracts.md).
- Hace falta Node 24 para construirla (ADR-0021). No cambia nada en el servidor: Node no llega a la
  imagen final.

## Orden de construcción

1. La base: colores, letra, sesión, contraseña, errores y pruebas.
2. Inicio y coches, con el modelo.
3. Foto de portada.
4. Buscar.
5. Subir documentos y su ficha.

La segunda entrega:

1. El visor, y abrir por la página encontrada.
2. Buscar en un documento, con su ruta en la API.
3. Anotaciones.
4. Compartir y la papelera.
5. Explorar, con su ruta en la API.
6. Clientes, el cliente de un coche y eliminar un coche.

Las fechas:

1. Ponerlas al subir y al corregir, verlas en las filas, y los avisos en el documento y en el coche.
2. «Caduca pronto» en el inicio, y el manual de uso.

## Pendiente para otros módulos

- **E11.** Que el `admin` cambie el nombre de la aplicación y le ponga un logo. Lo pidió el propietario
  el 2026-12-24. Son de toda la instalación, no de cada taller, porque se ven antes de entrar. Está
  especificado en [`admin_spec.md`](admin_spec.md), parte 3 (ADR-0026). La web ya los dice y los
  cambia desde «Nombre y logo». Falta que, sin logo propio, enseñe el de Open Garage (ADR-0027), y su
  apartado en el manual de administración.
- **E12.** Que se pueda instalar y avise de que hay una versión nueva. Al instalarla, su icono y su
  nombre serán los que haya puesto el `admin`: el icono, el cuadrado que saca el servidor del logo. Sin
  logo propio, el de Open Garage, que la web llevará desde la E11 (ADR-0027).
- **Rellenar un coche con fotos.** Lo pidió el propietario el 2026-12-25. Falta su especificación, y
  decidir cuándo se hace:
  - El VIN y la matrícula se pueden leer de una foto hecha con el móvil. Si no se leen bien, se piden a
    mano.
  - Se puede subir una foto del permiso de circulación o de la ficha técnica. Con ella se rellenan los
    datos del coche que estén vacíos, y nunca los que ya tienen algo.
  - Ese permiso o esa ficha queda como documento del coche.

  Lo que habrá que cuidar: lo leído se enseña para confirmarlo antes de guardarlo. Se lee en el propio
  servidor, nunca fuera (`DATA-R011`). El permiso lleva el nombre y la dirección de una persona: no puede
  acabar compartido con la comunidad ni en la ficha del cliente (`DATA-R013`, `CUS-R001`).
- **El libro de mantenimiento de cada coche.** Lo pidió el propietario el 2026-12-25. Es el registro de
  intervenciones que estaba previsto para la Fase 2. Falta su especificación, y decidir cuándo se hace:
  - En cada coche se apunta cada mantenimiento: a qué kilómetros, qué se le ha hecho y anotaciones.

  Lo que ya está decidido: es privado del taller (ADR-0012). Lo que habrá que preguntar: qué más datos
  lleva, quién lo corrige y lo borra, si se le pueden unir facturas y fotos, y si los kilómetros del coche
  se ponen al día con él.

## Preguntas abiertas

- Ninguna.
