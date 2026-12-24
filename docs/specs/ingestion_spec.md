# Spec — `ingestion`

- **Contexto:** `documents`. No es un contexto nuevo: el texto y la versión en PDF salen del
  documento y desaparecen con él.
- **Épica:** `E7`
- **Estado:** aprobada
- **ADRs relacionados:** 0004, 0005, 0007, 0017, 0018, 0019

## Propósito

Preparar en segundo plano lo que se sube: sacar su texto, para poder buscar dentro, y convertir
Word y Excel a PDF, para poder verlos sin descargarlos.

## Alcance

- Sacar el texto de los PDF, los TXT, los Word y los Excel.
- Leer con OCR las páginas escaneadas y las fotos.
- Crear la versión en PDF de Word y Excel, y servirla.
- Mostrar en cada documento si ya está preparado, y dejar que su taller lo vuelva a intentar.
- Preparar también los documentos que ya hubiera.

## Fuera de alcance

- Buscar en el texto (E8) y el visor (E9). Hasta entonces el texto se guarda, pero no se ve.
- Pantallas: empiezan en E8.
- Corregir a mano lo que el OCR lea mal.
- Leer letra manuscrita, y entender esquemas o tablas: solo se guardan las palabras.
- Otros idiomas que español e inglés. Se cambian con `OCR_LANGS`.
- Volver a preparar uno que salió bien, o todos a la vez, cuando mejore un programa.
- Mostrar cuántas páginas faltan, y cuáles.
- Filtrar la lista por los que han fallado.

## Entidades y ciclo de vida

| Entidad | Descripción | De quién es |
|---|---|---|
| `DocumentChunk` | El texto de una página, y de dónde salió. En un TXT, un trozo de unos 3.000 caracteres | Del taller del documento |
| `Preparation` | Cómo va la preparación de un documento | Del taller del documento |
| Versión en PDF | Un fichero creado a partir de un Word o un Excel | Del taller del documento |

```
            todo ha terminado
Pendiente ─────────────────────► Listo
    ▲  │
    │  └─ no se ha podido ─────► Fallido
    └──────── reintentar ───────────┘
```

Uno listo también se puede reintentar si le falta alguna página que no se pudo leer (`ING-R009`).

Un documento pendiente o fallido se consulta y se descarga igual que cualquier otro (`DOC-R004`).

## Qué se hace con cada formato

| Formato | Texto | Versión en PDF |
|---|---|---|
| PDF | El que ya trae cada página. Si no trae, con OCR | No hace falta |
| JPG, PNG y WebP | Con OCR | No hace falta |
| TXT | El suyo | No hace falta |
| Word y Excel | El de su versión en PDF, página a página, igual que un PDF | Sí |

## Quién puede hacer qué

| Acción | `user` | `owner` | `admin` |
|---|---|---|---|
| Ver cómo va la preparación de un documento que puede ver | Sí | Sí | Sí |
| Ver la versión en PDF de un documento que puede ver | Sí | Sí | Sí |
| Volver a intentar un documento de su taller | Sí | Sí | Sí |
| Volver a intentar uno compartido por otro taller | No | No | No |

El `admin` puede, además, reintentar de una vez todo lo que ha fallado en la instalación, sin ver
de qué documentos se trata (`JOB-R007`).

## Reglas de negocio

| ID | Regla |
|---|---|
| `ING-R001` | El fichero original no se modifica nunca. Lo que se prepara es un derivado: se puede volver a crear. |
| `ING-R002` | El OCR solo lee las páginas que no traen texto aprovechable, y las fotos. |
| `ING-R003` | Lo rápido va antes que el OCR. El OCR trabaja por tandas de dos minutos y entre una y otra pasa lo que esté esperando. |
| `ING-R004` | El OCR sigue donde se quedó: no vuelve a leer una página ya leída. |
| `ING-R005` | De cada página se guarda si el texto venía en el fichero o es de OCR, con qué programa se sacó, su versión y la fecha. |
| `ING-R006` | Una página que no se puede leer no impide leer las demás. El documento avisa de que le falta texto. |
| `ING-R007` | Al preparar un documento no se abre ninguna conexión ni se ejecuta nada de lo que lleve dentro. |
| `ING-R008` | Un documento que agota la memoria o el tiempo falla él solo: el worker sigue con el siguiente. |
| `ING-R009` | Cualquier cuenta del taller puede volver a intentar un documento suyo que ha fallado, o al que le faltan páginas que no se pudieron leer. |

Aclaraciones:

- **`ING-R001`.** Las fotos de un Word se reducen, y las hojas de Excel se ajustan al ancho de la
  página, pero en una copia que después se borra. Al descargar se recibe el original.
- **`ING-R002`.** Se decide página a página: muchos manuales mezclan páginas escaneadas y páginas
  con texto. Se considera aprovechable si tiene al menos 20 letras o números y menos del 10 % son
  símbolos sin significado, que no se guardan. Un esquema con pocas palabras pasará por el OCR:
  tarda unos segundos y puede encontrar más.
- **`ING-R003`.** Un manual escaneado de 300 páginas tarda unos 25 minutos. Sin tandas, un Word
  subido después no se vería hasta que terminase.
- **`ING-R006`.** Pasa también con lo que supera los límites de más abajo.
- **`ING-R007`.** Un Word puede enlazar una imagen de internet, y un Excel, pedir datos a una
  página. Esos huecos quedan vacíos en la versión en PDF.
- **`ING-R009`.** Subirlo otra vez no serviría: se rechaza por repetido (`DOC-R003`). Si le faltan
  páginas, solo se leen esas: el servidor podía estar ocupado o sin memoria en ese momento. Lo que
  falta por superar un límite no cambia al reintentar.

## Límites

Medidos en el servidor (ADR-0019). Superarlos no impide subir ni descargar el documento.

| Qué | Límite | Si se supera |
|---|---|---|
| Páginas que se leen | Las 5.000 primeras | Falta texto (`is_partial`) |
| Texto que se guarda | 20 MB por documento, sin contar el del OCR | Falta texto (`is_partial`) |
| Leer una página con OCR | 1 minuto | Esa página se queda sin texto |
| Convertir un Word o un Excel | 5 minutos, y la memoria del worker | Falla la preparación |

Con el worker en 1 GB caben un Word con unas 100 fotos de móvil y un Excel de 100.000 filas y 20
columnas.

## Invariantes

- Todo texto pertenece a un documento que existe, y al taller de ese documento.
- Ninguna página está guardada dos veces.
- Preparar un documento dos veces deja lo mismo que prepararlo una.
- Mientras se lee o se convierte no hay ninguna transacción abierta (`PERS-R002`).
- Un documento listo no tiene ningún trabajo pendiente, salvo el OCR si está desactivado.

## Casos particulares

- **OCR desactivado** (`OCR_ENABLED=false`). Lo que ya trae texto se prepara igual. Lo escaneado
  queda listo, pero avisa de que le falta texto. Al activarlo, se lee sin subirlo otra vez.
- **OCR mal instalado.** Falla y se reintenta, sin dar por leída ninguna página.
- **PDF con contraseña.** No se puede leer y falla. Si solo tiene prohibido copiar o imprimir, sí
  se lee: el texto se usa para encontrar el documento y no sale de la aplicación.
- **Página girada, o foto hecha con el móvil de lado.** Se endereza antes de leerla.
- **Foto dañada.** Falla, como un PDF dañado: no es una página suelta que falte.
- **Disco de los documentos desconectado.** Falla y se reintenta. No se toma por un fichero dañado.
- **Foto sin texto, o página en blanco.** Queda lista y sin texto. Las palabras que el OCR lee con
  poca seguridad se descartan, para no llenar las búsquedas de letras sueltas.
- **Excel ancho.** Cada hoja se pone apaisada y ajustada al ancho de la página, salvo que ya lleve
  su propio ajuste a página.
- **Documento en la papelera.** Se prepara igual: se puede recuperar.
- **Documento eliminado mientras se prepara.** No queda ni su texto ni su versión en PDF.
- **El mismo fichero en dos talleres.** Se prepara dos veces y cada uno guarda lo suyo. Si el
  segundo estuviera listo al instante, su taller sabría que otro ya lo tenía (`WKS-R004`).

## Validaciones

Ninguna: las rutas nuevas no reciben datos.

## Errores esperados

| Código | Cuándo | Qué ve el usuario |
|---|---|---|
| `not_found` | El documento no existe, es privado de otro taller o ya no se comparte | «No se encontró el documento» |
| `not_found` | Se pide la versión en PDF de uno que no la tiene, o no la tiene todavía | «Este documento no tiene versión en PDF» |
| `permission_denied` | Se reintenta uno compartido por otro taller | «No tienes permiso para esta operación» |

Motivos por los que falla la preparación. Se suman a los de [`jobs`](jobs_spec.md):

| Motivo | Cuándo | ¿Se repite solo? | Qué ve el usuario |
|---|---|---|---|
| `damaged` | El fichero está dañado | No | «El fichero está dañado y no se puede leer» |
| `protected` | El PDF tiene contraseña | No | «El PDF tiene contraseña. Sube una copia sin ella para poder buscar dentro» |
| `too_complex` | Agota la memoria o el tiempo | Solo si es el tiempo: el servidor podía estar ocupado | «Es demasiado grande para prepararlo. Puedes descargar el original» |
| `storage_full` | Quedarían menos de 2 GB libres | Sí | «No queda espacio para prepararlo» |

Para `unexpected_error` e `interrupted`, el usuario ve «No se ha podido preparar. Vuelve a
intentarlo».

## Privacidad

- El texto de un documento es tan privado como el documento: lo ven los mismos (`WKS-R006`).
- El texto, el título, el nombre del fichero y su ruta no aparecen en los registros (`DATA-R002`).
- Los programas que abren los ficheros no reciben las claves de `.env` (`SEC-R015`).
- El worker no tiene red (ADR-0019).

## Excepciones a reglas existentes

| Regla | Excepción | Motivo |
|---|---|---|
| `WKS-R003` | El worker busca un documento solo por su identificador, sin decir el taller | No hay sesión de la que tomarlo. Lo toma del propio documento y lo usa en todo lo demás. Ninguna ruta usa esa consulta |

## Retención

- El texto y la versión en PDF se borran al eliminar el documento, no al enviarlo a la papelera.
- El texto ocupa unos 2,5 KB por página. El PDF depende de las fotos, casi 1 MB cada una: el de un
  Word de 320 MB con 100 fotos de móvil ocupa 81 MB, y el de un Excel de 100.000 filas, 9 MB.

## Dependencias

- Depende de E5 (los documentos y sus ficheros) y E6 (la cola).
- `documents` no importa `jobs`. Pregunta cómo va un documento, y pide reintentarlo, a través de un
  puerto que une `container.py` (`ARCH-R002`).
- Cuando un documento necesita OCR, `documents` emite `ScannedPagesFound`, y `jobs` lo pone en la
  cola en la misma transacción (`ARCH-R010`).

## Instalación

- El worker usa una imagen propia, con LibreOffice: unos 500 MB más de disco. La API no lo lleva.
- El worker tiene un tope de 1 GB de memoria, que se ajusta en `.env`.
- **No hace falta ampliar la memoria del servidor.** Cuándo convendría hacerlo está en ADR-0019.

## Pendiente para otros módulos

- **E8.** Buscar en el texto, e indexar lo que ya esté preparado. Decidirá cómo se entera de que un
  documento está listo. Con las pantallas, decidirá también cuándo se ofrece reintentar uno al que
  le falta texto: si es por un límite, no sirve de nada.
- **E9.** El visor, que usará la versión en PDF de Word y Excel.
- **E11.** No incluir las versiones en PDF en las copias de seguridad, o sí: se pueden volver a
  crear. Comprobar que no sobra ninguna en el disco.
- **`sources`.** Si es el worker quien descarga de internet, necesitará una salida limitada, porque
  ahora no tiene red.

## Preguntas abiertas

- Ninguna.
