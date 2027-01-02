# Gobierno del dato

- **Estado:** vigente
- **Fecha:** 2026-09-05

## Clasificación

| Clase | Datos | Tratamiento |
|---|---|---|
| Público | Taxonomía, códigos OBD2 genéricos y de marca, modelos de vehículo | Sin restricción |
| Interno | Documentos compartidos | Todos los usuarios autenticados |
| Privado del taller | Documentos no compartidos, coches, anotaciones, notas de los códigos de avería, clientes, intervenciones | Solo usuarios de ese taller |
| Sensible | Hash de contraseña, token de sesión, VIN, matrícula, datos de clientes, claves de API | Nunca en logs ni en nombres de fichero |

## Datos personales

Cada taller guarda los datos mínimos de sus clientes (ADR-0013):

| Dato | Dónde | Obligatorio |
|---|---|---|
| Nombre o alias | Ficha de cliente | Sí |
| Teléfono | Ficha de cliente | No |
| Notas | Ficha de cliente | No |
| Matrícula | Coche | No |

La lista es cerrada (`CUS-R001`). Son privados del taller y, al borrar un cliente, se
eliminan de forma definitiva (`DATA-R014`). Sus coches se quedan en el taller, sin cliente
(`CUS-R006`).

**Límites que hay que reconocer:**

- Las notas son texto libre: la aplicación no puede controlar lo que se escribe en ellas.
- Un cliente borrado sigue en las copias de seguridad antiguas hasta que se renuevan.
- La matrícula, el alias, las notas y la foto de sus coches se conservan y pueden decir de quién
  eran. Para quitarlos hay que cambiarlos o eliminar el coche (`VEH-R008`).
- Quien administra el servidor puede leer la base de datos y las copias de todos los
  talleres.

Este planteamiento vale para aficionados. Antes de dar de alta un taller que cobre por su
trabajo hay que revisarlo (ADR-0013).

## Datos que pueden salir del equipo

Con la IA externa desactivada, ninguno. Si el administrador la activa (ADR-0011):

| Dato | ¿Sale? |
|---|---|
| Conversación con el asistente | Sí |
| Fragmentos necesarios de documentos compartidos | Sí |
| Documentos privados del taller | No (`DATA-R011`) |
| Documentos completos y embeddings | No (`DATA-R011`, `DATA-R012`) |
| VIN, matrícula, alias, anotaciones y datos de clientes o usuarios | No (`DATA-R011`) |

**Límite que hay que reconocer:** la aplicación no puede impedir que alguien escriba
un VIN o un teléfono en la propia pregunta. El aviso del asistente debe recordarlo.

## Calidad

| Regla | Comprobación |
|---|---|
| Categoría obligatoria | Se rechaza el documento sin categoría (`DOC-R001`) |
| VIN válido | 17 caracteres, sin `I`, `O` ni `Q` (`VEH-R002`) |
| Rango de años coherente | `año_hasta >= año_desde` |
| Sin duplicados | `sha256` único; ante colisión se ofrece vincular (`DATA-R006`) |
| Ingesta sin estados ambiguos | Pendiente, listo o fallido, con el motivo visible |

## Trazabilidad (lineage)

Todo texto indexado registra:

| Campo | Ejemplo |
|---|---|
| Origen | `native` \| `ocr` |
| Motor | `pdftotext` \| `tesseract` |
| Versión | `5.3.4` |
| Fecha de extracción | `2026-09-05T10:22:00Z` |

Esto permite reprocesar de forma selectiva cuando mejore un motor, y saber por qué
un documento concreto no aparece en las búsquedas.

El texto, la versión en PDF de Word y Excel, el índice FTS5 y los embeddings son **derivados** y
reconstruibles desde los ficheros originales (`DATA-R010`). Perderlos es una molestia, no una pérdida de datos.

## Retención

Sin borrado automático. Borrado lógico, con purga manual por el administrador. Estas son las
excepciones:

| Qué | Cómo se borra |
|---|---|
| Clientes (`DATA-R014`) | De forma definitiva |
| Categorías vacías (`TAX-R007`) | De forma definitiva |
| Modelos que no usa ningún coche ni documento (`VEH-R007`) | De forma definitiva |
| Anotaciones (`DOC-R015`) | De forma definitiva |
| Códigos de avería (`OBD-R006`) | De forma definitiva. Las notas de los talleres sobre ellos se quedan |
| Notas de los códigos de avería (`OBD-R007`) | De forma definitiva |
| Coches (`VEH-R008`) | Se archivan. El responsable de su taller los elimina |
| Fotos de portada de los coches (`VEH-R009`) | De forma definitiva, también al cambiarlas por otra |
| Documentos (`DOC-R012`) | Van a la papelera. El responsable de su taller los elimina |

Un documento en la papelera desaparece de las búsquedas, pero conserva su fichero hasta que se
elimina.

## Auditoría

Se registra en `audit_log`: creación y desactivación de talleres y cuentas,
restablecimiento de contraseñas, borrado definitivo de documentos, clientes y coches, compartir un
documento y dejar de compartirlo, cambios en la taxonomía,
en los modelos de vehículo y en los códigos de avería, cambios de configuración, y restauración de copias
de seguridad. Quién, qué, cuándo. Nunca el contenido del dato sensible.

## Copias de seguridad

| Aspecto | Decisión |
|---|---|
| Alcance | Base de datos **y** ficheros. Una copia con solo la BD es inútil (`DATA-R008`) |
| Contenido | Todos los talleres, con datos de clientes: guardar en un sitio de confianza |
| Destino | `BACKUP_TARGET_PATH`: disco externo o recurso de red |
| Modo | Manual desde el panel de administración, y programada |
| Restauración | Desde la propia aplicación, con confirmación explícita |
| Verificación | Una copia sin restaurar nunca es una copia de la que fiarse. Conviene probar la restauración periódicamente |
| Derivados | El índice y los embeddings no se respaldan: se reconstruyen |

## Origen de los modelos de partida

| Dato | Fuente | Licencia |
|---|---|---|
| Años de cada generación | Wikipedia en inglés. Cada fila guarda el artículo y su versión | CC BY-SA |
| Combustible, cilindrada y potencia | Registro de vehículos de Países Bajos (RDW), datos abiertos | Dominio público |

- Consultadas en diciembre de 2026. Ver un artículo en la versión consultada:
  `https://en.wikipedia.org/w/index.php?oldid=<versión>`.
- En 122 generaciones, los años se leyeron del texto del artículo o se dedujeron de la
  generación siguiente, porque su ficha no los daba.
- De cada generación se tomaron los motores más frecuentes entre los vehículos matriculados.
  El registro publica también matrículas: se usaron solo para cruzar sus tablas y no se guardó
  ninguna.
- **Límite que hay que reconocer:** son los motores habituales en Países Bajos. Alguno común en
  España puede faltar, sobre todo diésel y motos.

## Origen de los códigos de avería

| Dato | Fuente | Licencia |
|---|---|---|
| Códigos genéricos: título, descripción, causas y síntomas | OBDex, revisado entre octubre y noviembre de 2026 | CC0, dominio público |
| Códigos de marca: título | Wal33D/dtc-database, solo los que dicen su marca | MIT. No dice de dónde salen los datos |
| Códigos de marca que esa lista no trae: título | OBDb: Volkswagen, Hyundai, Peugeot y Nissan | CC-BY-SA-4.0: se cita, y la traducción de sus textos sigue con la misma licencia |

- Consultadas en enero de 2027: OBDex en el commit `143c98a`, Wal33D/dtc-database en `a39716f` y
  OBDb en un commit por marca, que da ADR-0032. Por qué estas y qué se descartó: ADR-0030 y
  ADR-0032. Sus licencias, en
  [`backend/tools/obd_catalog/LICENSES.md`](../../backend/tools/obd_catalog/LICENSES.md).
- Se preparan con `backend/tools/obd_catalog`, que lee las fuentes tal como las da GitHub y apunta
  de qué commit salen. La traducción se guarda en su `translations.jsonl`, una vez por texto en
  inglés y con la tanda de la que sale. Las pruebas comprueban de nuevo toda la traducción guardada
  con el glosario del momento. Su orden `export` escribe el fichero de datos que carga la migración,
  una línea por código con su fuente y sus textos en español y en inglés, y solo si está todo
  traducido.
- **Traducidas al español con IA** (Claude Opus 5.5) al preparar los datos, con un glosario fijo y comprobaciones
  automáticas: ningún código, banco, sensor, cilindro, número ni unidad cambia. El propietario
  revisa una muestra de los códigos más comunes antes de dar por buena cada forma de traducir. Nadie
  lee la traducción entera, y la aplicación avisa en cada ficha de que es una traducción automática
  (`OBD-R004`).
- Cada texto traducido conserva su original en inglés. Cada código dice de qué fuente sale y qué
  versión del catálogo escribió sus textos. Lo que corrige el `admin` queda marcado, y las versiones
  nuevas del catálogo no lo tocan (`OBD-R005`).
- De OBDex no se toman el coste ni las horas de reparación, ni el alemán.
- **Límites que hay que reconocer:**
  - No se sabe de dónde salen los códigos de la lista de marca de Wal33D/dtc-database. El
    propietario lo sabe y acepta el riesgo de derechos de autor.
  - Los códigos de marca cubren sobre todo marcas americanas y japonesas. Audi, Cupra, Seat y Skoda
    usan los de Volkswagen, que son del grupo (ADR-0031). Hyundai y Peugeot tienen los de OBDb, y
    Citroën usa los de Peugeot (ADR-0032), pero de Peugeot son solo 13. Faltan Renault, Dacia, DS,
    Fiat, Opel y Volvo.
  - Las descripciones se ven en inglés hasta que llega su tanda de traducción.

## Documentación de terceros

Los documentos compartidos los ven todos los talleres de esta instalación (ADR-0014), y la
aplicación no los publica fuera de ella. Compartirlos entre varias personas puede cambiar su situación
respecto a los derechos de autor; el propietario lo conoce y lo acepta. Abrirla a más
gente o hacerla pública exige revisarlo antes.
