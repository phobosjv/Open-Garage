# 05 — Datos

## Clasificación

| Clase | Datos | Tratamiento |
|---|---|---|
| Público | Taxonomía, códigos OBD2 genéricos y de marca, modelos de vehículo | Sin restricción |
| Interno | Documentos compartidos | Todos los usuarios autenticados |
| Privado del taller | Documentos no compartidos, coches y sus fotos, anotaciones, notas de los códigos de avería, clientes, intervenciones | Solo usuarios de ese taller |
| Sensible | Hash de contraseña, token de sesión, VIN, matrícula, datos de clientes, claves de API | Nunca en logs ni en nombres de fichero |

## Reglas

| ID | Regla |
|---|---|
| `DATA-R001` | *Derogada por ADR-0013.* Prohibía guardar datos de clientes. La sustituyen `CUS-R001`, `DATA-R013` y `DATA-R014`. |
| `DATA-R002` | El VIN, la matrícula y los datos de clientes son sensibles: no aparecen en logs ni en nombres de fichero. |
| `DATA-R003` | Los ficheros se referencian con **ruta relativa** a `STORAGE_ROOT`, para permitir mover el almacén a un disco externo sin migrar datos. |
| `DATA-R004` | *Lineage*: todo texto indexado registra su origen (`native` / `ocr`), el motor, su versión y la fecha de extracción. |
| `DATA-R005` | Retención: sin borrado automático. Borrado lógico y purga manual por administrador. Excepciones: `DATA-R014`, `TAX-R007`, `VEH-R007`, `VEH-R008`, `VEH-R009`, `DOC-R012`, `DOC-R015`, `OBD-R006`, `OBD-R007` y la rotación de copias de seguridad (`OPS-R002`). |
| `DATA-R006` | Deduplicación por `sha256` del contenido. Ante duplicado se avisa y se ofrece vincular, no duplicar. |
| `DATA-R007` | Los ficheros binarios nunca se guardan en la base de datos. |
| `DATA-R008` | Una copia de seguridad incluye siempre la base de datos **y** los ficheros. Una copia con solo la BD es una copia inútil. |
| `DATA-R009` | Toda acción de administración (crear cuenta, borrar documento, editar taxonomía, restaurar copia) se registra en `audit_log`. |
| `DATA-R010` | El texto extraído, la versión en PDF de Word y Excel, el índice FTS5 y los embeddings son **derivados**: deben poder reconstruirse por completo desde los ficheros originales. |
| `DATA-R011` | A un proveedor externo solo se envían la conversación y los fragmentos necesarios de documentos **compartidos**. Nunca documentos privados ni completos, VIN, matrícula, alias, anotaciones ni datos de clientes o usuarios. |
| `DATA-R012` | Los embeddings se generan siempre en local: hacerlo fuera enviaría todo el archivo documental. |
| `DATA-R013` | Los datos de clientes viven solo en su ficha, en la matrícula del coche y en documentos privados del taller. Nunca en documentos compartidos ni en categorías. |
| `DATA-R014` | Borrar un cliente elimina sus datos de forma definitiva. Es una excepción a `DATA-R005`. |

## Calidad del dato

- Un documento sin categoría no se acepta (`DOC-R001`).
- Un VIN informado se valida: 17 caracteres, sin `I`, `O` ni `Q`.
- Un modelo de vehículo con rango de años incoherente (`año_hasta < año_desde`) se rechaza.
- La ingesta que falla no deja el documento en estado ambiguo: está pendiente, listo o fallido.
  El motivo del fallo es visible, y también si le falta texto.

## Aviso sobre documentación de terceros

Los documentos compartidos los ven todos los talleres de esta instalación (ADR-0014). La
aplicación no los publica fuera de ella. Abrirla a más gente
o hacerla pública exige revisar antes los derechos de autor.
