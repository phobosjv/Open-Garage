# ADR-0019 — Preparar los documentos sin agotar el servidor

- **Estado:** aceptado
- **Fecha:** 2026-12-23
- **Reglas relacionadas:** `ING-R001` a `ING-R008`, `ARCH-R008`, `PERS-R002`, `FND-R006`,
  `DATA-R004`, `DATA-R010`

## Contexto

ADR-0005 eligió Tesseract para el OCR, y ADR-0018, LibreOffice para convertir Word y Excel. Los dos
dejaron pendiente medir cuánto gastan. El servidor tiene 3,9 GB de memoria, sin memoria de
intercambio y compartidos con otros proyectos, y le quedan unos 2,2 GB disponibles (ADR-0017). Si se
agotan, el sistema cierra programas, y pueden ser los de otro proyecto.

Medido en ese servidor el 2026-12-23, con documentos inventados y en contenedores sin red:

| Trabajo | Tiempo | Memoria |
|---|---|---|
| OCR de una página A4 a 300 ppp, también girada | 5 s | 126 MB |
| Word con 40 fotos de 12 megapíxeles, tal cual | No termina | Más de 1.300 MB |
| El mismo, con las fotos reducidas a 1.600 píxeles | 47 s | 452 MB |
| Word con 100 fotos, reducidas | 35 s | 832 MB |
| Excel de 20.000 filas y 20 columnas, con etiquetas de accesibilidad | 23 s | 614 MB, y un PDF de 103 MB |
| El mismo, sin etiquetas | 18 s | 308 MB, y un PDF de 2 MB |
| Excel de 100.000 filas, sin etiquetas | 86 s | 1.086 MB, y un PDF de 9 MB |
| Texto de un PDF de 480 páginas, con `pdftotext` | 0,8 s | 20 MB |
| El mismo, con `pypdf` | 18 s | 61 MB |
| El mismo, con `pdfminer` | 35 s | 50 MB |

- La memoria es la suma de los procesos y cuenta dos veces la que comparten. Con el Excel de 100.000
  filas, el contenedor no pasó de 629 MB.
- Los tiempos varían con lo ocupado que esté el servidor. El del Word de 40 fotos incluye el primer
  arranque de LibreOffice, que es más lento.
- Un plano A1 entero gastaba 296 MB en el OCR. Limitado a 5.000 píxeles por lado gasta 128, y se
  leen el 93 % de las palabras en vez del 97 %.

El OCR gasta poca memoria, pero tarda: unos 25 minutos por cada 300 páginas. LibreOffice es rápido,
pero su memoria depende de lo que lleve dentro el documento.

## Alternativas consideradas

### Para los Word y Excel grandes

**A — Más memoria en el servidor.** No cambia nada en la aplicación. Pero no pone un límite: siempre
habrá un documento mayor.

**B — Reducir las fotos antes de convertir, y un tope de memoria.** Gasta unas tres veces menos. Las
fotos se ven con menos detalle en la versión en PDF; el original lo conserva.

**C — No convertir los grandes.** Es lo más simple, pero deja fuera los Word con fotos de móvil, que
son los que más se harán en un taller.

### Para que el OCR no bloquee la cola

**D — El documento entero de una vez.** Es lo más simple, pero nadie vería un Word recién subido
mientras se lee un manual largo.

**E — Por tandas, guardando cada página.** Entre tanda y tanda pasa lo que espera, y un corte no
obliga a empezar de nuevo. A cambio hay un tipo de trabajo más.

**F — Dos trabajos a la vez.** Descartada por ADR-0004: haría que todo lo demás respondiera peor.

## Decisión

**B y E.**

- El worker tiene un tope de **1 GB** de memoria, ajustable en `.env`. Cada programa externo se
  ejecuta aparte y es el primero que se cierra si falta memoria. Se comprobó: cae la conversión, el
  worker sigue y hace la siguiente.
- El OCR se decide página a página y trabaja por tandas de dos minutos.
- El texto de los PDF se saca con `pdftotext`, que ya estaba en la imagen. La aplicación
  deja de necesitar `pypdf`, `pdfminer.six`, `pdf2image` y `pytesseract`.
- El PDF se crea sin etiquetas de accesibilidad.
- El worker no tiene red. No la necesita, y así ningún documento puede usarla.

**No hace falta ampliar la memoria del servidor.** Con el worker al máximo quedaría algo más de 1 GB
para los demás proyectos.

## Lo que ADR-0018 dejó pendiente

- **Memoria con imágenes y tope del contenedor.** Resuelto arriba.
- **Enlaces externos.** Un Word y un Excel enlazaban una web de prueba, accesible desde el propio
  contenedor, y un fichero del servidor. No abrieron ninguno de los dos.
- **Hojas anchas.** Ajustarlas al ancho funciona: 2.000 filas de 20 columnas pasan de 114 páginas a
  40, con todas las columnas juntas.
- **Disco.** LibreOffice y las letras ocupan unos 490 MB, no 377.

## Consecuencias

**Positivas**
- Un documento problemático falla él solo, y se sabe por qué.
- Un Word se ve al poco de subirlo, aunque haya manuales escaneados en la cola.
- El tope de memoria protege también a los demás proyectos del servidor.

**Negativas y deuda aceptada**
- Un Word con más de unas 100 fotos, o un Excel de más de 100.000 filas, puede no convertirse. Se
  descarga el original, pero no se puede buscar en él.
- En la versión en PDF, una foto ampliada se ve peor que en el original.
- Un lector de pantalla entenderá peor las tablas de la versión en PDF.
- El tiempo depende de lo ocupado que esté el servidor. Por eso el tope es de cinco minutos, tres
  veces más que lo más lento que se ha medido.

**Cuándo reconsiderar**
- Si se suben a menudo documentos que no caben. Con 6 GB en el servidor, el worker podría tener 2.
- Si se instalan más proyectos en el servidor y quedan menos de 1,5 GB disponibles.
- En la Fase 2, si se usa en este servidor un modelo local para la búsqueda por significado.
- Cuando `sources` necesite que el worker descargue de internet.
