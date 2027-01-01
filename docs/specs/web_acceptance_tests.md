# Criterios de aceptación — `web`

> Fuente de verdad de los tests (`TEST-R002`). Se escriben antes del código y no se
> modifican para que pasen (`TEST-R001`).

Todos los talleres, cuentas, coches, clientes y documentos de prueba son inventados.

## Camino feliz

### AC-001 — Entrar y salir
- **Dado** una cuenta con su contraseña definitiva
- **Cuando** entra
- **Entonces** ve el inicio con el nombre de su taller.
- **Y** al salir vuelve a la pantalla de entrar.

### AC-002 — Contraseña temporal
- **Dado** una cuenta con la contraseña temporal
- **Cuando** entra, o abre cualquier otra dirección
- **Entonces** solo puede cambiar la contraseña o salir, y no se le vuelve a pedir la temporal que acaba
  de escribir.
- **Y** al cambiarla llega al inicio.

### AC-003 — Volver a donde se iba
- **Dado** la dirección de la ficha de un coche y ninguna sesión
- **Cuando** se abre y se entra
- **Entonces** se ve esa ficha.

### AC-004 — Inicio
- **Dado** un taller con 14 coches
- **Cuando** se abre el inicio
- **Entonces** salen los 11 primeros por alias, con su foto o con «Poner foto», y «Añadir coche».
- **Y** «Todos» muestra los 14.
- **Y** en un taller sin coches, solo «Añadir coche».

### AC-005 — Añadir un coche
- **Dado** un modelo que ya está en la lista
- **Cuando** se escribe un alias, se busca el modelo por marca y nombre, se elige y se guarda
- **Entonces** se ve la ficha del coche nuevo.

### AC-006 — Añadir un coche de un modelo que no está
- **Dado** el formulario de un coche, con el alias escrito
- **Cuando** se crea el modelo sin salir de él
- **Entonces** queda elegido y el alias sigue escrito.
- **Y** si el modelo ya existía, se ofrece usarlo.

### AC-007 — Corregir, archivar y recuperar
- **Dado** la ficha de un coche
- **Cuando** se cambian sus kilómetros
- **Entonces** la ficha muestra los nuevos.
- **Cuando** se archiva
- **Entonces** desaparece del inicio, está en los archivados y se ofrece «Deshacer».
- **Y** «Deshacer», o recuperarlo desde su ficha, lo devuelve al inicio.

### AC-008 — Foto con la proporción correcta
- **Dado** una foto de 4.000 × 3.000 píxeles
- **Cuando** se elige para un coche
- **Entonces** no se pide encuadrarla, se ve cómo queda y, al guardar, sale en la ficha y en el inicio.
- **Y** lo que se ha enviado es un JPG de 1.200 × 900 sin ubicación.

### AC-009 — Foto que hay que encuadrar
- **Dado** una foto en vertical
- **Cuando** se elige, se mueve, se amplía y se recorta
- **Entonces** se ve el resultado antes de guardar, y es lo que había dentro del marco.
- **Y** el marco nunca se sale de la foto.
- **Y** se puede hacer también solo con el teclado.

### AC-010 — Buscar de todo
- **Dado** un coche, un cliente y dos documentos que llevan una misma palabra
- **Cuando** se busca
- **Entonces** salen en tres grupos: coches, clientes y documentos.
- **Y** el teléfono del cliente es un enlace para llamar.

### AC-011 — Buscar para un coche
- **Dado** documentos suyos, de su modelo, del mismo modelo con otro motor y generales
- **Cuando** se busca desde su ficha
- **Entonces** solo salen documentos, bajo los cuatro títulos y en ese orden.
- **Y** al quitar el coche elegido, la búsqueda se repite sin él.

### AC-012 — Buscar dentro
- **Dado** un manual con «par de apriete de la culata» en la página 42
- **Cuando** se busca «par culata» con el interruptor encendido
- **Entonces** se ve el trozo, el número 42 y las dos palabras resaltadas.
- **Y** un lector de pantalla también las anuncia como resaltadas.

### AC-013 — Solo está dentro
- **Dado** tres documentos con una palabra que solo está en su texto
- **Cuando** se busca con el interruptor apagado
- **Entonces** se dice que hay tres que la tienen dentro, y un toque los muestra.

### AC-014 — Volver a los resultados
- **Dado** una búsqueda con resultados
- **Cuando** se abre un documento y se vuelve
- **Entonces** siguen las palabras, los filtros, los resultados y la altura a la que se estaba.

### AC-015 — Subir un documento
- **Dado** un PDF llamado `frenos_ibiza_v2.pdf`
- **Cuando** se elige
- **Entonces** el título es «Frenos ibiza v2».
- **Cuando** se eligen el tipo, la categoría y un coche, y se envía
- **Entonces** se ve cuánto lleva, y al terminar, su ficha con ese coche.
- **Y** la ficha pasa sola de «Preparándolo» a lista.

### AC-016 — Abrir y descargar
- **Dado** un PDF, una foto, un TXT, un Word con versión en PDF y otro sin ella
- **Cuando** se mira la ficha de cada uno
- **Entonces** el PDF, la foto y el primer Word se abren en el visor, el TXT en otra pestaña, y todos se
  descargan. Del Word se abre el PDF y se descarga el original.
- **Y** desde el visor también se abren en otra pestaña, y ahí sale el documento, no la web, aunque esté
  en marcha la copia de la aplicación.

### AC-017 — Corregir un documento
- **Dado** un documento del taller
- **Cuando** se cambian el título, la categoría, un coche y un modelo
- **Entonces** la ficha muestra lo nuevo.

### AC-018 — Quitar la foto
- **Dado** un coche con foto
- **Cuando** se elige quitarla
- **Entonces** se pregunta antes, y se dice que se borra para siempre.
- **Y** al confirmar, la ficha y el inicio muestran «Poner foto».

### AC-019 — Abrir por la página encontrada
- **Dado** un manual de 60 páginas con «par de apriete de la culata» en la 42
- **Cuando** se busca dentro, y se toca ese resultado
- **Entonces** el visor se abre por la 42, con esas palabras en amarillo.
- **Y** al volver, la búsqueda sigue como estaba.

### AC-020 — Moverse por un documento
- **Dado** un PDF de 60 páginas con índice, abierto en el visor
- **Cuando** se desliza, se escribe un número de página, se elige un capítulo o se amplía
- **Entonces** se ve lo que toca, y siempre dice en qué página se está.
- **Y** al recargar, sigue en la misma página.

### AC-021 — Buscar en un documento
- **Dado** un documento con una palabra en cinco páginas, una leída con OCR, y en una anotación
- **Cuando** se busca en el visor
- **Entonces** salen las seis, en orden, cada una con su trozo, y un toque lleva a ella.
- **Y** si se llega desde una búsqueda, la caja ya trae sus palabras.
- **Y** al buscar otra cosa, lo que está en amarillo cambia y queda a la vista, aunque la página esté
  ampliada.
- **Y** si se pasa a otra página antes de que llegue la del resultado, no se vuelve a ella.
- **Y** al volver a abrir la ventana sigue lo buscado, por el último resultado tocado.
- **Y** si el texto no se ha leído entero, se avisa de que puede estar en más páginas.

### AC-022 — Ver una foto
- **Dado** una foto subida como documento
- **Cuando** se abre
- **Entonces** se ve en el visor, derecha y entera, y se puede ampliar. Nada habla de páginas.

### AC-023 — Anotar
- **Dado** el visor en la página 42
- **Cuando** se escribe una anotación
- **Entonces** queda con esa página, quién la escribió y cuándo, en el visor y en la ficha.
- **Y** quien la escribió puede corregirla y borrarla, y al tocar su página se va a ella.

### AC-024 — Compartir y dejar de compartir
- **Dado** un responsable y un documento de su taller
- **Cuando** elige compartirlo
- **Entonces** ve antes qué verán los demás, y al confirmar, la ficha dice que lo ven todos los talleres.
- **Cuando** deja de compartirlo y lo confirma
- **Entonces** vuelve a decir que solo lo ve su taller.
- **Y** de una foto dice que se comparte sin la ubicación, y de lo demás, que se conservan los datos
  internos.

### AC-025 — Papelera
- **Dado** un documento del taller
- **Cuando** se envía a la papelera
- **Entonces** no se pregunta, se ofrece «Deshacer», y deja de salir en la búsqueda y al explorar.
- **Y** al volver a la búsqueda de la que se venía, tampoco sale.
- **Y** está en la papelera, y desde ahí se recupera.

### AC-026 — Eliminar para siempre
- **Dado** un responsable y un documento en la papelera
- **Cuando** elige eliminarlo
- **Entonces** se pregunta antes y se dice qué se pierde. Al confirmar, desaparece.

### AC-027 — Explorar
- **Dado** documentos en «Frenos» y en su subcategoría «Discos y pastillas»
- **Cuando** se entra en «Frenos»
- **Entonces** su número suma los dos, salen sus subcategorías con los suyos, y debajo todos los
  documentos.
- **Y** al entrar en la subcategoría salen solo los de ella, con el camino para volver.
- **Y** «De quién» cambia los números y la lista, y sigue elegido al entrar en otra y al volver.

### AC-028 — Un cliente nuevo y su coche
- **Dado** un coche sin cliente
- **Cuando** se corrige y se crea el cliente ahí mismo
- **Entonces** la ficha del coche dice de quién es, con un botón para llamar.
- **Y** la ficha del cliente muestra ese coche.

### AC-029 — Corregir y borrar un cliente
- **Dado** un cliente con un coche activo y otro archivado
- **Cuando** el responsable elige borrarlo
- **Entonces** ve los dos coches y qué conservan. Al confirmar, el cliente desaparece y los coches se
  quedan sin él.

### AC-030 — Eliminar un coche
- **Dado** un responsable y un coche archivado, con un documento que solo es suyo
- **Cuando** elige eliminarlo para siempre
- **Entonces** se le dice qué se pierde y qué va a la papelera. Al confirmar, el coche desaparece y el
  documento está en ella.

### AC-031 — El manual
- **Dado** cualquier cuenta con la sesión abierta
- **Cuando** elige «Manual de uso» en el menú
- **Entonces** el manual se abre en otra pestaña, y la web sigue donde estaba.
- **Y** llega entero aunque tarde más de 5 segundos.

### AC-032 — Para qué coches sirve
- **Dado** un documento nuevo, sin elegir para qué coches sirve
- **Cuando** se envía
- **Entonces** no se sube, y el formulario pide elegirlo.
- **Cuando** se añaden una marca y un modelo, y después se marca «Todos los coches»
- **Entonces** se quitan los dos.
- **Cuando** se desmarca, se añade una marca y se envía
- **Entonces** su ficha dice esa marca.

### AC-033 — Ponerle fechas
- **Dado** una foto de una ITV
- **Cuando** se sube con su fecha y con la de caducidad
- **Entonces** su ficha dice las dos.
- **Cuando** se corrige y se quita la de caducidad
- **Entonces** ya no sale, y la otra sigue.

### AC-034 — Caduca pronto
- **Dado** un documento caducado, otro que caduca dentro de 10 días y otro dentro de 60, cada uno con
  un coche
- **Cuando** se abre el inicio
- **Entonces** «Caduca pronto» enseña los dos primeros, en ese orden, con sus coches, «Caducó el…» y
  «Caduca el…».
- **Y** un toque lleva a su ficha.
- **Y** si no hay nada que caduque, el bloque no sale.

### AC-035 — Avisos en el coche y en el documento
- **Dado** un coche con una ITV caducada
- **Cuando** se abren su ficha y la de la ITV
- **Entonces** las dos avisan.
- **Cuando** se sube una ITV nueva para ese coche, de la misma categoría, que caduca dentro de un año
- **Entonces** no avisan el coche, la ITV vieja ni el inicio, y la vieja sigue enseñando su fecha.

### AC-036 — La fecha en las filas
- **Dado** un coche con documentos de distintas fechas, y uno sin fecha
- **Cuando** se abre su ficha
- **Entonces** cada uno enseña su fecha, si la tiene, y van del más nuevo al más antiguo. El que no la
  tiene, por cuándo se subió.

## Casos límite

### AC-101 — Listas largas
- **Dado** más coches o más documentos encontrados de los que caben en una página
- **Cuando** se pulsa «Ver más»
- **Entonces** se añaden los siguientes, sin repetir ninguno.

### AC-102 — Búsquedas seguidas
- **Dado** una búsqueda lenta en marcha
- **Cuando** se hace otra
- **Entonces** solo se ven los resultados de la segunda, aunque la primera conteste después.

### AC-103 — Un grupo falla
- **Dado** que la búsqueda de clientes responde con un error
- **Cuando** se busca
- **Entonces** se ven los coches y los documentos, y el grupo de clientes dice que ha fallado.

### AC-104 — Textos largos y pantallas pequeñas
- **Dado** un alias y el nombre de un modelo de 60 caracteres, y un título de 150, sin espacios
- **Cuando** se ven en un móvil de 320 píxeles de ancho, o con la letra al doble
- **Entonces** nada se sale de la pantalla ni tapa a otra cosa, y no hay que moverse en horizontal.

### AC-105 — Nombre de fichero de la cámara
- **Dado** una foto llamada `IMG_2041.jpg`
- **Cuando** se elige para subirla
- **Entonces** el título queda vacío y el tipo es «Foto».

### AC-106 — Documento repetido
- **Dado** un fichero que el taller ya tiene, y un coche elegido
- **Cuando** se sube
- **Entonces** se ofrece ver el que ya existe y vincularlo a ese coche.
- **Y** si está en la papelera, recuperarlo.

### AC-107 — Documento de otro taller
- **Dado** un documento compartido por otro taller
- **Cuando** una cuenta corriente abre su ficha
- **Entonces** puede abrirlo, descargarlo y vincularlo a sus coches.
- **Y** no se le ofrece corregirlo ni reintentar su preparación.

### AC-108 — Estados de la preparación
- **Dado** un documento en cada caso de la tabla «Cuándo se ofrece volver a intentarlo», y uno que ha
  fallado por un motivo que la web no conoce
- **Cuando** se abre su ficha
- **Entonces** muestra su texto, y el botón solo donde dice la tabla.
- **Y** si al reintentar vuelve igual, dice que no se puede leer nada más y el botón desaparece.

### AC-109 — Cancelar un envío
- **Dado** un documento a medio enviar
- **Cuando** se cancela
- **Entonces** se vuelve al formulario, con todo lo escrito, y el servidor no lo ha guardado.

### AC-110 — Salir sin guardar
- **Dado** un formulario con cambios
- **Cuando** se intenta ir a otra pantalla
- **Entonces** se pregunta antes. Sin cambios, no.

### AC-111 — Versión nueva
- **Dado** la web abierta con un formulario a medias
- **Cuando** se instala una versión nueva en el servidor
- **Entonces** la página no se recarga, y la próxima vez que se abre es la nueva.

### AC-112 — Buscar sin palabras
- **Dado** la caja de búsqueda vacía
- **Cuando** se busca con un coche o un filtro elegido
- **Entonces** salen todos los documentos que le sirven o que lo cumplen, y ni coches ni clientes.
- **Y** si no hay nada elegido, no se pide nada al servidor.

### AC-113 — Foto sin guardar
- **Dado** una foto elegida para un coche
- **Cuando** se intenta salir, falla al guardarla o la sesión termina
- **Entonces** la foto sigue ahí, con su encuadre, y se puede guardar. Al salir se pregunta antes.

### AC-114 — Foto pequeña o transparente
- **Dado** un PNG transparente de 400 × 300 píxeles
- **Cuando** se pone de portada
- **Entonces** no se amplía, y lo transparente queda blanco.

### AC-115 — Filtrar
- **Dado** documentos de varios tipos y categorías
- **Cuando** se elige un tipo y una categoría que tiene subcategorías
- **Entonces** salen los que cumplen las dos cosas, también los de sus subcategorías, y se lee qué se ha
  elegido.
- **Y** al quitarlo, la búsqueda se repite sin filtro.

### AC-116 — El navegador no apunta lo que se busca
- **Dado** la caja de búsqueda, en cualquiera de sus pantallas
- **Cuando** se mira cómo está hecha
- **Entonces** le pide al navegador que no guarde lo escrito ni lo revise.

### AC-117 — Una búsqueda detrás de otra
- **Dado** una búsqueda general, y otra hecha después desde la ficha de uno de sus coches
- **Cuando** se vuelve dos veces atrás
- **Entonces** se ve la primera, con sus palabras y sus resultados.

### AC-118 — En la papelera
- **Dado** un documento que está en la papelera
- **Cuando** se abre su ficha
- **Entonces** lo dice, y se puede recuperar ahí mismo.

### AC-119 — Fallo al corregir a medias
- **Dado** un documento del que se cambian el título y los coches, y un fallo al desvincular uno
- **Cuando** se guarda otra vez
- **Entonces** se termina lo que faltaba.

### AC-120 — Página escaneada
- **Dado** un resultado que está en una página escaneada
- **Cuando** se toca
- **Entonces** el visor se abre por ella, sin nada en amarillo y sin ningún error.

### AC-121 — Página que no existe
- **Dado** una anotación en la página 900 de un documento de 60, o ese número escrito a mano
- **Cuando** se va a ella
- **Entonces** se queda en la última, y lo dice.

### AC-122 — Lo que no se ofrece
- **Dado** una cuenta corriente del taller
- **Cuando** mira un documento, la papelera, un cliente, un coche archivado y una anotación ajena
- **Entonces** no se le ofrece compartir, eliminar para siempre, borrar el cliente, eliminar el coche ni
  borrar la anotación.

### AC-123 — Anotar lo que comparte otro
- **Dado** un documento compartido por otro taller
- **Cuando** se escribe una anotación
- **Entonces** se guarda, y se ha dicho antes que solo la ve el propio taller.
- **Y** el otro taller no la ve.

### AC-124 — Papelera de uno compartido
- **Dado** un documento que el taller comparte
- **Cuando** se elige enviarlo a la papelera
- **Entonces** al responsable se le ofrece dejar de compartirlo, y a los demás se les dice a quién
  pedirlo. No se envía sin ese paso.
- **Y** si falla después de dejar de compartirlo, la ficha dice que ya solo lo ve su taller, y se puede
  repetir.

### AC-125 — Ya lo comparte otro
- **Dado** un documento cuyo fichero ya comparte otro taller
- **Cuando** se intenta compartir
- **Entonces** se dice, y se ofrece ver el que ya está.

### AC-126 — Categoría vacía
- **Dado** una categoría sin documentos
- **Cuando** se explora
- **Entonces** sale igual, y al entrar dice que no hay ninguno y ofrece subir uno, con ella ya elegida.
- **Y** si se están viendo solo los compartidos, no lo ofrece.

### AC-127 — Anotación a medias
- **Dado** una anotación sin guardar
- **Cuando** se cambia de página, falla al guardarla o termina la sesión
- **Entonces** el texto sigue ahí. Al salir se pregunta antes.
- **Y** en el visor también sigue ahí al cerrar la ventana y volver a abrirla.

### AC-128 — Algo que otra persona ha borrado
- **Dado** una anotación, un cliente o un documento que alguien borra mientras se está viendo
- **Cuando** se intenta corregir
- **Entonces** se dice que ya no está, y no se pierde lo escrito.
- **Y** si era una anotación, lo escrito se puede guardar como una nueva.

### AC-129 — Caduca antes que su fecha
- **Dado** un documento, al subirlo o al corregirlo
- **Cuando** se pone una caducidad anterior a su fecha
- **Entonces** el formulario lo dice junto a «Caduca el», y no se envía.

### AC-130 — El día no se mueve
- **Dado** un dispositivo con la hora de Nueva York, y un documento que caduca el 3 de marzo de 2027
- **Cuando** se mira su ficha
- **Entonces** dice el 3 de marzo, no el 2.

### AC-131 — Fechas de lo que comparte otro
- **Dado** un documento caducado que comparte otro taller
- **Cuando** se mira su ficha
- **Entonces** enseña sus fechas, pero no avisa.
- **Y** al compartir uno con fechas, la pregunta dice que también se verán.

## Casos de error

### AC-201 — Acceso fallido
- **Dado** una contraseña incorrecta
- **Cuando** se intenta entrar
- **Entonces** se ve el mensaje del servidor y el usuario sigue escrito.
- **Y** tras cinco fallos, cuánto hay que esperar.

### AC-202 — Datos no válidos
- **Dado** un formulario con un campo que el servidor rechaza
- **Cuando** se envía
- **Entonces** el mensaje sale junto a ese campo, el teclado va a él y lo demás no se pierde.

### AC-203 — Sin conexión con el servidor
- **Dado** el servidor apagado
- **Cuando** se abre la web, se busca o se guarda algo
- **Entonces** se dice que no hay conexión y qué comprobar, lo escrito sigue ahí y se puede repetir.

### AC-204 — Error inesperado
- **Dado** que la API responde `internal_error`, o algo que no es de la API
- **Cuando** ocurre en cualquier pantalla
- **Entonces** se ve el mensaje y, si lo hay, su identificador. Nunca una pantalla en blanco.

### AC-205 — La sesión termina a mitad de un formulario
- **Dado** un formulario a medias y la sesión cerrada desde otro dispositivo
- **Cuando** se guarda y se vuelve a entrar con la misma cuenta
- **Entonces** el formulario sigue como estaba y se puede guardar.
- **Y** se empieza en la contraseña: el usuario ya está puesto.
- **Y** si entra otra cuenta, va al inicio y no ve nada de lo anterior.
- **Y** al subir un documento grande pasa lo mismo: se pide entrar, no se dice que no hay conexión.

### AC-206 — Fichero que no se admite
- **Dado** un fichero que supera el máximo, uno de un tipo no admitido y uno que solo descubre el
  servidor, como un Word con macros
- **Cuando** se eligen o se envían
- **Entonces** los dos primeros se rechazan antes de enviar nada, y el tercero, con el mensaje del
  servidor.
- **Y** si el `admin` ha bajado el máximo después de abrir la pantalla, se aplica el nuevo, también sin
  enviar nada.

### AC-207 — Foto que no se puede abrir
- **Dado** un fichero que el navegador no sabe abrir como foto
- **Cuando** se elige como portada
- **Entonces** se dice y se puede elegir otra. El coche conserva la que tenía.

### AC-208 — No existe
- **Dado** la dirección de un coche o un documento que no existe o es de otro taller, y una dirección
  inventada
- **Cuando** se abre
- **Entonces** se dice que no se ha encontrado, igual en los dos primeros casos, y se ofrece ir al
  inicio.

### AC-209 — El fichero cambia después de elegirlo
- **Dado** un fichero elegido para subirlo
- **Cuando** otro programa lo modifica y después se envía
- **Entonces** se pide elegirlo otra vez, y lo demás no se pierde.

### AC-210 — El visor no puede con él
- **Dado** un PDF dañado, uno con contraseña y uno que desaparece mientras se ve
- **Cuando** se abren
- **Entonces** cada uno dice lo que pasa y ofrece abrirlo en otra pestaña o descargarlo. Nunca una
  pantalla en blanco.

### AC-211 — Se corta la conexión en el visor
- **Dado** un documento a medio leer
- **Cuando** se corta la conexión y se pasa a una página que no había llegado
- **Entonces** se dice y se puede repetir. Lo que ya se veía sigue ahí.
- **Y** si lo que ha terminado es la sesión, se pide entrar y se sigue por la misma página.

## Privacidad y seguridad

### AC-301 — Lo que se busca no deja rastro
- **Dado** una búsqueda por una matrícula, con filtros y un coche elegido
- **Cuando** se mira la dirección, el historial, el almacenamiento del navegador y los registros del
  servidor
- **Entonces** no está en ninguno.

### AC-302 — Al salir no queda nada
- **Dado** una sesión que ha visto coches, clientes y resultados
- **Cuando** se sale y se pulsa el botón de volver
- **Entonces** se ve la pantalla de entrar.
- **Y** en el dispositivo no queda ninguna respuesta de la API guardada por la web, salvo el nombre y el
  logo de la aplicación, que no son de nadie (`ADM-R006`).

### AC-303 — Nada de fuera
- **Dado** un recorrido por todas las pantallas
- **Cuando** se anotan todas las peticiones del navegador
- **Entonces** todas van al propio servidor.

### AC-304 — Texto que parece código
- **Dado** un alias, un título, un cliente y una página de un documento que contienen HTML
- **Cuando** se ven en cualquier pantalla, también en los trozos encontrados
- **Entonces** se lee el texto tal cual y no se ejecuta nada.

### AC-305 — Cabeceras
- **Dado** la web servida por nginx
- **Cuando** se piden una página, un fichero de `/assets/` y uno de `/api/`
- **Entonces** los dos primeros llevan la política de contenido y las cabeceras que ya había, cada uno
  con su `Cache-Control`.
- **Y** el tercero conserva las suyas.

### AC-306 — Un PDF con malas intenciones
- **Dado** un PDF inventado con JavaScript, un formulario, un fichero adjunto, enlaces a internet y una
  letra preparada para ejecutar código
- **Cuando** se abre en el visor y se toca todo
- **Entonces** no se ejecuta nada, no se pide nada a otro sitio y no se sale de la aplicación.
- **Y** un enlace a otra página del documento sí funciona.

### AC-307 — Lo leído no se queda
- **Dado** un documento visto en el visor, con palabras buscadas dentro
- **Cuando** se miran la dirección, el historial y el almacenamiento del navegador
- **Entonces** no está el documento ni lo que se buscó.
- **Y** al salir y volver atrás no se ve.

## Accesibilidad

### AC-401 — Revisión automática
- **Dado** cada pantalla, en claro y en oscuro
- **Cuando** se revisa con axe
- **Entonces** no hay ningún incumplimiento de WCAG 2.1 A ni AA.

### AC-402 — Solo con el teclado
- **Dado** ningún ratón
- **Cuando** se entra, se añade un coche con foto, se busca y se sube un documento
- **Entonces** se puede hacer todo, se ve siempre dónde se está, y al cerrar una ventana el teclado
  vuelve a lo que la abrió.

### AC-403 — Tamaño de lo que se toca
- **Dado** cada pantalla en un móvil
- **Cuando** se miden los botones, los campos y los enlaces sueltos
- **Entonces** todos ocupan al menos 44 × 44 píxeles.

### AC-404 — El visor sin ratón
- **Dado** el visor abierto
- **Cuando** se usa solo el teclado, o un lector de pantalla
- **Entonces** se puede pasar de página, ampliar, buscar, anotar y salir.
- **Y** el lector dice en qué página se está y lee su texto, si el PDF lo lleva.

## Degradación

### AC-501 — Sin IA disponible
- **Dado** `LLM_ENABLED=false`
- **Cuando** se usa la web
- **Entonces** funciona con normalidad y no se ofrece el asistente.

### AC-502 — Sin conexión a internet
- **Dado** que ni el servidor ni el móvil tienen internet, pero están en la misma red
- **Cuando** se usa la web
- **Entonces** todo funciona y se ve igual.

## Rendimiento

### AC-601 — Primera visita
- **Dado** un navegador que nunca ha abierto la web
- **Cuando** abre la pantalla de entrar
- **Entonces** descarga 300 KB como mucho.

### AC-602 — Fotos y documentos
- **Dado** 14 coches con foto
- **Cuando** se abre la lista en un móvil
- **Entonces** solo se piden las fotos que se ven o están cerca.

### AC-603 — El visor no pesa al entrar
- **Dado** un navegador que nunca ha abierto la web
- **Cuando** entra, busca y mira una ficha
- **Entonces** no se ha descargado nada del visor. Al abrir un documento descarga 700 KB como mucho.

### AC-604 — Un documento enorme
- **Dado** un PDF escaneado de 250 MB y 300 páginas
- **Cuando** se abre por la 250 en un móvil
- **Entonces** se ve en menos de 15 segundos, sin haber descargado más de 40 MB.
- **Y** al recorrer 100 páginas, la memoria del navegador no crece sin parar.

## Trazabilidad

| Regla | Criterios |
|---|---|
| `WEB-R001` | AC-024, AC-026, AC-107, AC-122, AC-124, AC-206, AC-208 |
| `WEB-R002` | AC-014, AC-019, AC-025, AC-116, AC-117, AC-301, AC-307 |
| `WEB-R003` | AC-303, AC-306, AC-502 |
| `WEB-R004` | AC-304, AC-305, AC-306 |
| `WEB-R005` | AC-103, AC-201, AC-202, AC-203, AC-204, AC-207, AC-209, AC-210, AC-211 |
| `WEB-R006` | AC-006, AC-109, AC-110, AC-111, AC-113, AC-119, AC-127, AC-128, AC-202, AC-203, AC-205, AC-209 |
| `WEB-R007` | AC-205, AC-302, AC-307 |
| `WEB-R008` | AC-009, AC-012, AC-104, AC-401 a AC-404 |
| `WEB-R009` | AC-018, AC-026, AC-029, AC-030, AC-110, AC-113 |
| `WEB-R010` | AC-306 |
| `CUS-R001` a `CUS-R006` | AC-028, AC-029, AC-122 |
| `DATA-R013` | AC-006, AC-024 |
| `DOC-R002` | AC-032 |
| `DOC-R003` y `DOC-R008` | AC-106 |
| `DOC-R004` | AC-015, AC-016 |
| `DOC-R005` y `DOC-R010` | AC-024, AC-124, AC-125 |
| `DOC-R006` y `DOC-R015` | AC-023, AC-122, AC-123 |
| `DOC-R011` | AC-017, AC-107 |
| `DOC-R012` | AC-025, AC-026, AC-106, AC-118, AC-124 |
| `DOC-R013` | AC-030 |
| `DOC-R016` | AC-024 |
| `DOC-R017` | AC-033, AC-129, AC-130 |
| `DOC-R018` | AC-034, AC-035, AC-131 |
| `DOC-R019` | AC-035 |
| `IDN-R005` | AC-002 |
| `ING-R009` | AC-108 |
| `SEA-R004` | AC-013 |
| `SEA-R006` | AC-116, AC-301 |
| `SEA-R008` | AC-011 |
| `SEA-R011` | AC-036 |
| `SEC-R010` | AC-016, AC-305, AC-306 |
| `VEH-R008` | AC-007, AC-030 |
| `VEH-R009` y `VEH-R010` | AC-008, AC-009, AC-114, AC-207 |
| `WKS-R004` | AC-208 |

AC-001, AC-003, AC-004, AC-005, AC-010, AC-017, AC-020, AC-021, AC-022, AC-027, AC-031, AC-101,
AC-102, AC-105, AC-112, AC-115, AC-120, AC-121, AC-126, AC-501 y AC-601 a AC-604 comprueban los
apartados «Pantallas» y «Rendimiento» de la especificación, y los contratos.
