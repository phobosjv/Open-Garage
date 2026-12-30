# Spec — `documents`

- **Contexto:** `documents`
- **Épicas:** `E5`, y `E19` para las fechas
- **Estado:** aprobada
- **ADRs relacionados:** 0003, 0010, 0012, 0014, 0018

## Propósito

Guardar la documentación del taller, saber a qué coches y modelos sirve y no volver a perderla.
Cada taller decide qué documentos comparte con los demás.

## Alcance

- Subir un documento, consultarlo, descargarlo y corregir sus datos.
- Clasificarlo en una categoría y decir para qué coches sirve: todos, unas marcas, unos modelos o
  coches del taller.
- Compartirlo con los demás talleres y dejar de compartirlo.
- Enviarlo a la papelera, recuperarlo y eliminarlo para siempre.
- Escribir anotaciones sobre él.
- Ponerle su fecha y la de cuando caduca, y avisar de lo que caduca (E19).
- Ajustar el tamaño máximo de un documento, solo el `admin`.
- Lo que quedó pendiente en otros módulos: qué pasa con los documentos al borrar una categoría
  o un modelo, y al eliminar un coche.

## Fuera de alcance

- Pantallas: empiezan en E8. Hasta entonces se prueba desde `/api/docs`, en desarrollo.
- Buscar dentro de los documentos y de las anotaciones (E8), el OCR (E7) y el visor (E9). Están en
  [`search`](search_spec.md), [`ingestion`](ingestion_spec.md) y [`web`](web_spec.md).
- Convertir Word y Excel a PDF para verlos (E7, ADR-0018). Hasta entonces se descargan.
- Word y Excel antiguos (`.doc` y `.xls`). Hay que guardarlos antes como `.docx` o `.xlsx`.
- Vídeos y otros formatos.
- Subrayar o dibujar sobre una página.
- Un documento con varios ficheros. Diez fotos son diez documentos.
- Guardarse una copia propia de lo que comparte otro taller.
- Vaciar la papelera de una vez, y un límite de espacio por taller.
- Lo que la aplicación descargue de internet (`DOC-R007`): es de `sources`.
- Leer las fechas del propio documento: se escriben a mano.
- Avisar de lo que caduca fuera de la aplicación: por correo o en el móvil.
- Filtrar por fechas, y ordenar por ellas fuera de la ficha de un coche (`SEA-R011`).
- Las revisiones que tocan por kilómetros. Serán del libro de mantenimiento.

## Entidades y ciclo de vida

| Entidad | Descripción | De quién es | Estados |
|---|---|---|---|
| `Document` | Un fichero con su título, su tipo y su categoría | Del taller que lo sube | Privado, compartido o en la papelera |
| `StoredFile` | El fichero guardado en el disco | De la instalación | Existe mientras algún documento lo use |
| `Annotation` | Una nota escrita sobre un documento | Privada del taller que la escribe | Existe o se borra |

```
          compartir              borrar                 eliminar
Compartido ◄──────► Privado ◄──────────► Papelera ──────────────► Nada
          dejar de               recuperar
```

Todo documento empieza siendo privado. Lo que sale de la papelera también es privado.

## Quién puede hacer qué

| Acción | `user` | `owner` | `admin` |
|---|---|---|---|
| Consultar y descargar lo de su taller y lo compartido | Sí | Sí | Sí |
| Subir documentos y corregir los de su taller, también compartidos | Sí | Sí | Sí |
| Enviar a la papelera los de su taller, y recuperarlos | Sí | Sí | Sí |
| Vincular a los coches de su taller un documento propio o compartido | Sí | Sí | Sí |
| Escribir anotaciones, y modificar y borrar las suyas | Sí | Sí | Sí |
| Ver los avisos de lo que caduca en su taller | Sí | Sí | Sí |
| Borrar las anotaciones de otra persona de su taller | No | Sí | Sí |
| Compartir un documento de su taller, y dejar de compartirlo | No | Sí | Sí |
| Eliminar para siempre un documento de su papelera | No | Sí | Sí |
| Corregir los datos de un documento compartido por otro taller | No | No | Sí |
| Ajustar el tamaño máximo | No | No | Sí |
| Ver los documentos privados o las anotaciones de otro taller | No | No | No |

El `admin` hace de responsable solo en su propio taller. No puede retirar lo que comparte otro:
tiene que pedírselo a su responsable.

## Reglas de negocio

Las nueve primeras ya existían. Las demás se deciden aquí.

| ID | Regla |
|---|---|
| `DOC-R001` | Todo documento tiene **categoría obligatoria**. No se admite «sin clasificar». |
| `DOC-R002` | Un documento dice para qué coches sirve: todos (general), o las marcas, los modelos y las unidades a los que se vincula. Se elige al subirlo. |
| `DOC-R003` | La deduplicación es por `sha256`. Ante duplicado se avisa y se ofrece vincular, no duplicar. |
| `DOC-R004` | Un documento es consultable y descargable desde que se sube, aunque su indexación esté pendiente. |
| `DOC-R005` | Lo que sube una persona es **privado de su taller**. Compartirlo con la comunidad es una acción explícita, documento a documento y con confirmación (ADR-0014). |
| `DOC-R006` | Las anotaciones son privadas del taller, también las escritas sobre un documento compartido. Se buscan en un índice propio, filtrado por taller. |
| `DOC-R007` | Lo que la aplicación descarga por sí misma de internet es compartido. |
| `DOC-R008` | De un duplicado solo se avisa si el original es del propio taller o está compartido. El fichero físico se borra cuando ningún documento lo usa. |
| `DOC-R009` | El tamaño máximo de un documento lo ajusta el `admin` desde la web, y vale para todos los talleres. |
| `DOC-R010` | Solo el responsable del taller comparte un documento y deja de compartirlo. Al retirarlo, los demás dejan de verlo. Sus anotaciones y vínculos se guardan y vuelven si se comparte otra vez. |
| `DOC-R011` | Los datos de un documento compartido los corrigen su taller y el `admin`. |
| `DOC-R012` | Un documento se borra enviándolo a la papelera de su taller, y se puede recuperar. Solo el responsable lo elimina para siempre, y solo desde ahí. Uno compartido hay que dejar de compartirlo antes. |
| `DOC-R013` | Al eliminar un coche, van a la papelera los documentos privados que solo eran suyos. |
| `DOC-R014` | Se admiten PDF, fotos (JPG, PNG y WebP), texto (TXT), Word (`.docx`) y Excel (`.xlsx`), sin macros. |
| `DOC-R015` | Una anotación es un texto con página opcional. La modifica quien la escribió. La borran esa persona y el responsable del taller. |
| `DOC-R016` | Una foto compartida llega a los demás talleres sin la ubicación ni los demás datos que le añade el móvil. |
| `DOC-R017` | Un documento puede llevar dos fechas, las dos opcionales: la suya («Fecha») y la de cuando caduca o toca la siguiente («Caduca»). La segunda no es anterior a la primera. |
| `DOC-R018` | Se avisa de lo que caduca en los próximos 30 días y de lo que ya ha caducado. Solo a su taller y dentro de la aplicación: en el inicio, en la ficha del coche y en la del documento. |
| `DOC-R019` | Un aviso termina al quitar «Caduca», al enviar el documento a la papelera, o cuando cada uno de sus coches tiene otro documento del taller, de la misma categoría, que caduca más tarde. |

Aclaraciones:

- **`DOC-R002`.** Lo decidió el propietario el 2026-12-26. Hasta entonces era general todo lo que no
  tenía modelo ni coche, y un manual de usuario de Suzuki, compartido, salía en un Mercedes de otro
  taller. Ver «Para qué coches sirve».
- **`DOC-R003`.** Vincular es añadir el coche o el modelo al documento que ya existe. Si está en
  la papelera, se avisa para que se recupere. Dos talleres pueden tener el mismo documento
  privado sin saberlo.
- **`DOC-R005`.** La confirmación la pide la pantalla, que recuerda que el título y la
  descripción también se comparten.
- **`DOC-R010`.** Un taller puede quedarse sin un manual que usaba. A cambio, un error se corrige
  al momento. Lo que alguien ya descargó no se puede retirar. Si el taller se desactiva, lo que
  compartió sigue compartido.
- **`DOC-R012`.** Igual que con los coches (`VEH-R008`), hacen falta dos pasos para perder un
  documento, y el segundo lo da el responsable. Al eliminarlo se borran también las anotaciones y
  los vínculos de otros talleres, que ya no lo veían. La pantalla avisará de que otros pueden
  haberlo usado, sin decir si es así.
- **`DOC-R013`.** «Solo suyos» son los que no son generales ni están vinculados a ninguna marca, a
  ningún modelo ni a otro coche del taller. Los compartidos se quedan donde están. Lo que se recupere
  después no tendrá coche. Si otro taller vinculó el documento a un coche suyo mientras estuvo
  compartido, no cuenta: que no fuera a la papelera revelaría que alguien lo usaba (`WKS-R004`).
- **`DOC-R014`.** Se mira el contenido, no la extensión (`SEC-R009`). El texto es la excepción:
  no tiene ninguna marca que lo identifique, así que su nombre debe acabar en `.txt`.
- **`DOC-R015`.** Nadie modifica lo que firma otra persona.
- **`DOC-R016`.** Un móvil guarda en cada foto el lugar exacto donde se hizo, que suele ser el
  taller o la casa de alguien. El taller que la subió conserva la original. No se limpian los
  datos internos de los demás formatos, como el autor de un PDF.
- **`DOC-R017`.** Lo pidió el propietario el 2026-12-26, para las facturas, la ITV y las revisiones.
  «Fecha» es la del propio documento: cuándo se hizo la factura o se pasó la ITV. «Caduca» es cuándo
  vence, o cuándo toca la siguiente revisión. Valen en cualquier documento, sin cambiar las
  categorías, y se escriben a mano.
- **`DOC-R018`.** «Hoy» es el día en la zona del servidor (`TZ`). Lo que caduca hoy aún vale, y avisa
  como lo que caduca pronto. Los 30 días no se ajustan. Nada sale de la aplicación: ni correos ni
  avisos en el móvil, que necesitarían internet. De lo que comparte otro taller no se avisa aunque
  tenga fechas: no es de quien mira.
- **`DOC-R019`.** Es lo que pasa al renovar: la ITV nueva tapa la vieja sin hacer nada más. Solo
  cuentan los documentos del propio taller que no están en la papelera, y la categoría exacta, sin
  sus subcategorías. Por eso cada papel que caduca va en su propia categoría: si la ITV y las
  revisiones compartieran una, la revisión nueva taparía la ITV. El `admin` crea las que hagan falta,
  como «ITV» dentro de «Mantenimiento y revisiones» (`TAX-R003`). La aplicación no las trae.
- **`DOC-R018` y `DOC-R019`, los coches.** Solo cuentan los activos. Un documento cuyos coches están
  todos archivados no avisa, y vuelve a avisar si se recupera alguno. Uno sin coches no se tapa nunca:
  avisa hasta que se le quita «Caduca».

El propietario decidió `DOC-R010` a `DOC-R016` el 2026-12-23, y `DOC-R017` a `DOC-R019` el
2026-12-30.

## Borrar una categoría o un modelo con documentos

- El `admin` elige otra categoría u otro modelo, y pasan todos los documentos, también los
  privados de otros talleres y los que están en papeleras (`TAX-R002`, `VEH-R007`).
- Se le dice que hay documentos, pero no cuáles, cuántos ni de quién (`WKS-R005`).

## Para qué coches sirve

| Se elige | Dónde sale |
|---|---|
| General | En todos los coches. Si está compartido, también en los de los demás talleres |
| Marcas | Entre los generales, pero solo en los coches de esas marcas |
| Modelos | En los coches de esos modelos, y en los del mismo modelo con otro motor |
| Coches | En esos coches. Cada taller vincula los suyos, también a lo que comparte otro |

- Marcas, modelos y coches se pueden juntar. Uno general no lleva marcas ni modelos, porque ya sirve
  para todos, pero sí puede estar vinculado a coches.
- Al subirlo hay que elegir algo. Al corregirlo, la web tampoco deja quitarlo todo, pero la API sí:
  un documento se queda sin nada al eliminar su único coche, y el `admin` no ve los coches de otro
  taller para saber si le queda alguno.
- Sin nada, no sale en la ficha de ningún coche, pero se encuentra al buscar y al explorar.
- Las marcas se eligen de la lista de las que tienen algún modelo, y no cuentan las mayúsculas, las
  tildes, los espacios ni los signos (`VEH-R006`). Si una se queda sin modelos, el documento la
  conserva, y vuelve a salir en cuanto haya otro modelo de esa marca.
- Al instalar este cambio, los documentos sin modelo ni coche de su taller quedan como generales, que
  es lo que eran. Los que solo tenían coches dejan de serlo.

## Excepciones a reglas existentes

| Regla | Excepción | Motivo |
|---|---|---|
| `DATA-R005` | De la papelera elimina el responsable, no el `admin` (`DOC-R012`) | El `admin` no puede ver los documentos privados de otros talleres (`WKS-R005`): los borraría a ciegas |
| `DATA-R005` | Una anotación se borra de forma definitiva, sin papelera (`DOC-R015`) | Es un texto corto que borra quien lo escribió o el responsable |

## Invariantes

- Todo documento tiene un taller, una categoría y un fichero que existen.
- Un documento no cambia nunca de taller ni de fichero. Una versión nueva es otro documento.
- Ningún documento está compartido y en la papelera a la vez.
- Un taller no tiene dos documentos con el mismo fichero, tampoco en la papelera. Tampoco hay dos
  compartidos con el mismo.
- Un documento solo se vincula a coches del taller que lo vincula.
- Un documento general no tiene marcas ni modelos.
- «Caduca» nunca es anterior a «Fecha».

## Validaciones

Los textos se guardan sin espacios en los extremos ni repetidos. La descripción y las anotaciones
conservan sus saltos de línea. Todo lo que no se cumpla responde `validation_error`, salvo que se
diga otra cosa.

**Documento**

| Campo | Obligatorio | Regla |
|---|---|---|
| Fichero | Sí | Uno de los formatos admitidos, no vacío y sin superar el tamaño máximo |
| Título | Sí | De 1 a 150 caracteres, con alguna letra o número. Se puede repetir |
| Tipo | Sí | Manual, esquema, despiece, guía, ficha técnica, boletín, factura, foto u otro |
| Categoría | Sí | Existe |
| Descripción | No | Hasta 2.000 caracteres |
| Para qué coches | Al subirlo | General, o alguna marca, modelo o coche |
| Marcas | No | Hasta 20, y todas tienen algún modelo. Ninguna si es general |
| Modelos | No | Hasta 50, y todos existen. Ninguno si es general |
| Coches | No | Hasta 50 por taller. Todos existen y son del taller |
| Fecha | No | Un día, sin hora, entre 1900 y 2100 |
| Caduca | No | Igual, y no anterior a la fecha |

El **tipo** dice qué es el documento y la **categoría**, de qué trata: una factura de frenos es de
tipo «Factura» y va en «Frenos».

**Anotación**

| Campo | Obligatorio | Regla |
|---|---|---|
| Texto | Sí | De 1 a 4.000 caracteres |
| Página | No | De 1 a 99.999. No se comprueba que el documento la tenga |

**Tamaño máximo**

De 1 a 1.024 MB. Mientras el `admin` no lo cambie, vale `MAX_UPLOAD_MB` de `.env`, que son 200 MB.
Cambiarlo no afecta a lo que ya está guardado.

## Errores esperados

| Código | Cuándo | Qué ve el usuario |
|---|---|---|
| `not_found` | El documento no existe, es privado de otro taller o ya no se comparte | «No se encontró el documento» |
| `not_found` | La anotación no existe o es de otro taller | «No se encontró la anotación» |
| `not_found` | El coche que se vincula no existe o es de otro taller | «No se encontró el coche» |
| `permission_denied` | El rol no basta, o el documento es de otro taller | «No tienes permiso para esta operación» |
| `conflict` | El fichero ya está en el taller | «Ya tienes ese documento» |
| `conflict` | El fichero está en la papelera del taller | «Ya tienes ese documento, pero está en la papelera» |
| `conflict` | El fichero ya lo comparte otro taller | «Ese documento ya está compartido» |
| `conflict` | Borrar uno compartido | «Deja de compartirlo antes de borrarlo» |
| `conflict` | Compartir uno que está en la papelera | «Recupera el documento antes de compartirlo» |
| `conflict` | Eliminar uno que no está en la papelera | «Envía el documento a la papelera antes de eliminarlo» |
| `conflict` | Borrar una categoría con documentos sin elegir otra | «Hay documentos en esta categoría. Elige otra para ellos antes de borrarla» |
| `conflict` | Borrar un modelo con documentos sin elegir otro | «Hay documentos de este modelo. Elige otro para ellos antes de borrarlo» |
| `file_too_large` | Supera el tamaño máximo | «El documento supera el máximo de 200 MB», con el valor vigente |
| `storage_full` | No queda espacio para guardarlo | «No queda espacio para guardar el documento» |
| `validation_error` | Formato no admitido | «Solo se admiten PDF, fotos (JPG, PNG, WebP), texto (.txt), Word (.docx) y Excel (.xlsx)» |
| `validation_error` | Word o Excel con macros | «No se admiten documentos con macros» |
| `validation_error` | Fichero vacío | «El fichero está vacío» |
| `validation_error` | La categoría elegida no existe | «La categoría elegida no existe» |
| `validation_error` | Un modelo elegido no existe | «El modelo elegido no existe» |
| `validation_error` | Una marca elegida no tiene ningún modelo | «La marca elegida no existe» |
| `validation_error` | Al subirlo, no se dice para qué coches sirve | «Elige para qué coches sirve: todos, unas marcas, unos modelos o unos coches» |
| `validation_error` | Uno general lleva marcas o modelos | «Un documento general ya sirve para todos los coches. Quita las marcas y los modelos» |
| `validation_error` | Un coche elegido al subirlo no existe o es de otro taller | «El coche elegido no existe» |
| `validation_error` | Una fecha que no existe, o fuera de 1900 a 2100 | «Escribe una fecha entre 1900 y 2100» |
| `validation_error` | Caduca antes de su fecha | «Caduca antes de la fecha del documento. Revisa las dos» |

## Espacio en disco

El servidor se comparte con otros proyectos. No se acepta un documento si al guardarlo quedarían
menos de 2 GB libres. Llenar el disco pararía también lo demás.

## Privacidad

- El título, la descripción, el nombre original del fichero y las anotaciones no aparecen en los
  registros, en `audit_log` ni en los mensajes de error (`DATA-R002`).
- En el disco, el nombre del fichero no contiene nada de lo que escribió la persona.
- De un documento compartido, los demás talleres ven el título, la descripción, el tipo, la
  categoría, las fechas, si es general, las marcas y los modelos. **No** ven qué taller lo
  comparte, el nombre original del fichero ni a qué coches está vinculado.
- Un documento compartido no debe contener datos de clientes (`DATA-R013`). La aplicación no puede
  comprobarlo: por eso lo comparte solo el responsable y se puede retirar.
- Las copias de seguridad anteriores conservan lo que se elimine después, hasta que se renuevan.

## Dependencias

- Depende de E2 (`Principal`, `AuditLog`, las rutas protegidas y el nombre de quien anota), E3
  (las categorías) y E4 (las marcas, los modelos y los coches).
- Ningún contexto importa a otro (`ARCH-R002`): los une `container.py`.
- Desde E6 emite `DocumentIngested` al subir un documento, para que entre en la cola de
  [`jobs`](jobs_spec.md).
- Lo que ocurre al borrar un modelo, una categoría o un coche no va por eventos: quien borra
  necesita saber si hay documentos, y un evento no responde.
- Los avisos (E19) necesitan de E4 qué coches del taller están activos y su alias, y el día de hoy
  en la zona de `TZ`, que ya lee `config.py`.

## Pendiente para otros módulos

- **E7.** Extraer el texto de lo que se sube y preparar la versión en PDF de Word y Excel. Está en
  [`ingestion`](ingestion_spec.md). E6 ya lo pone en cola, incluido lo que hubiera antes.
- **E8.** Buscar en documentos y anotaciones, con el filtro de `WKS-R006`. Está en
  [`search`](search_spec.md).
- **E11.** Comprobar que cada documento tiene su fichero y que no sobra ninguno en el disco.
- **`sources`.** Los documentos que descargue la aplicación no serán de ningún taller
  (`DOC-R007`). Hasta entonces, todos lo son.
- **E9.** Confirmar al compartir, y avisar antes de eliminar un documento o un coche. Está en
  [`web`](web_spec.md), con la cuenta de documentos por categoría que necesita para explorar.

## Preguntas abiertas

- Ninguna.
