# Contratos — `web`

> **Fuente de verdad** (`API-R001`). Añadir es posible; cambiar o quitar, no.

La web no define ninguna ruta de la API. Aquí están sus propias direcciones, qué rutas usa cada
pantalla y qué guarda en el dispositivo. Qué muestra cada una, en [`web_spec.md`](web_spec.md).

## Direcciones

| Dirección | Pantalla |
|---|---|
| `/entrar` | Entrar |
| `/cuenta/contrasena` | Cambiar la contraseña |
| `/` | Inicio |
| `/buscar` | Buscar |
| `/coches` | Todos los coches |
| `/coches/archivados` | Los archivados |
| `/coches/nuevo` | Añadir un coche |
| `/coches/:id` | La ficha de un coche |
| `/coches/:id/editar` | Corregir sus datos |
| `/coches/:id/foto` | Poner o cambiar su foto |
| `/documentos/subir` | Subir un documento |
| `/documentos/:id` | La ficha de un documento |
| `/documentos/:id/editar` | Corregir sus datos |
| `/documentos/:id/ver` | El visor |
| `/explorar` | Las categorías principales |
| `/explorar/:id` | Una categoría, con sus documentos |
| `/papelera` | La papelera |
| `/clientes` | Todos los clientes |
| `/clientes/nuevo` | Añadir un cliente |
| `/clientes/:id` | La ficha de un cliente |
| `/clientes/:id/editar` | Corregir sus datos |

Las ocho últimas son de la segunda entrega.

- Todas menos `/entrar` exigen sesión. Sin ella se va a `/entrar`, y al entrar, a la que se pedía.
- Con la contraseña temporal sin cambiar, todas llevan a `/cuenta/contrasena`.
- `:id` es el identificador de la API. Es lo único que va en la dirección: ni lo que se busca, ni el
  coche elegido para buscar o para subir (`WEB-R002`).
- «Volver» lleva a la pantalla anterior. Si no la hay, porque se llegó escribiendo la dirección o
  acabando de entrar, lleva a la que tiene por encima: de la ficha de un coche, a la lista.
- `/manual-de-uso.pdf` no es una pantalla: es el manual, tal cual. No exige sesión, porque no lleva
  ningún dato de nadie.
- El título de la pestaña es el de la pantalla, sin el alias ni el título del documento: quedaría en
  el historial.

## Qué usa cada pantalla

Todas bajo `/api/v1`.

| Pantalla | Rutas |
|---|---|
| Al abrir la web | `GET /sessions/current` |
| Entrar y salir | `POST /sessions`, `DELETE /sessions/current` |
| Cambiar la contraseña | `PUT /accounts/me/password` |
| Inicio y coches | `GET /vehicles`, y en el inicio `GET /expiring-documents` |
| Buscar | `POST /document-searches`, `POST /vehicle-searches`, `POST /customer-searches`, `GET /vehicles`, `GET /categories` |
| Ficha de un coche | `GET` y `PATCH /vehicles/{id}`, `DELETE /vehicles/{id}/photo`, `POST /document-searches` con `vehicle_id` y sin palabras, `GET /expiring-documents` con `vehicle_id` |
| Formulario de un coche | `POST /vehicles`, `PATCH /vehicles/{id}`, `GET /vehicle-models`, `POST /vehicle-models`, `GET /vehicle-brands` |
| Foto | `GET /vehicles/{id}` y `PUT /vehicles/{id}/photo` |
| Subir | `GET /document-settings`, `GET /categories`, `GET /vehicles`, `GET /vehicles/{id}`, `GET /vehicle-models`, `POST /documents`; y ante un repetido, `GET` y `PATCH /documents/{id}` y `PUT /documents/{id}/vehicles/{id}` |
| Ficha de un documento | `GET /documents/{id}`, `GET /documents/{id}/expiry-notice` si es del taller y caduca, las anotaciones, `GET /categories`, `GET /vehicles/{id}`, `GET /vehicle-models/{id}`, `POST /documents/{id}/retries`, y enlaces a `/file` y `/pdf`. Compartir y la papelera, más abajo |
| Visor | `GET /documents/{id}`, `/file` o `/pdf` por partes, `POST /documents/{id}/searches` y las anotaciones |
| Anotaciones | `GET` y `POST /documents/{id}/annotations`, `PATCH` y `DELETE /documents/{id}/annotations/{id}` |
| Compartir | `GET /categories` y `GET /vehicle-models/{id}` para enseñar qué se verá, y `PUT` y `DELETE /documents/{id}/sharing` |
| Papelera | `GET /documents?trashed=true`, `GET /categories`, `PATCH` y `DELETE /documents/{id}` |
| Explorar | `GET /categories`, `GET /category-document-counts`, `GET /documents` con `category_id` y, si se elige, `own` o `shared` |
| Clientes | `GET` y `POST /customers`, `GET`, `PATCH` y `DELETE /customers/{id}`, `GET /vehicles?customer_id=…`, también con `archived=true` |
| Cliente de un coche | `GET /customers`, `GET /customers/{id}`, `POST /customers`, y `customer_id` en `POST /vehicles` y `PATCH /vehicles/{id}` |
| Eliminar un coche | `DELETE /vehicles/{id}` |
| Corregir un documento | Los `GET` de su ficha, `GET /vehicles`, `GET /vehicle-models`, `PATCH /documents/{id}`, `PUT` y `DELETE /documents/{id}/vehicles/{id}` |

- Al buscar se piden los tres grupos a la vez. Con un coche elegido, solo los documentos.
- Una búsqueda nueva cancela la anterior: nunca se muestran resultados de otras palabras.
- Los nombres de las categorías se piden una vez al abrir la pantalla. Si no llegan, los documentos se
  ven igual, sin ellos.
- Al explorar, el árbol y los números se piden una vez, y no al pasar de una categoría a otra. Si los
  números no llegan, lo dice y se puede explorar igual.
- La ficha de un documento pendiente vuelve a preguntar cada 5 segundos durante el primer minuto y
  después cada 30, y solo mientras se está viendo.
- Las listas largas se piden por páginas, con «Ver más»: 24 coches, 24 clientes, 20 modelos o 20
  documentos. El inicio pide 11 coches, y 5 de los que caducan. Al buscar, los coches y los clientes
  empiezan por 3, y «Ver todos» trae hasta 24 más. La ficha de un coche pide 10 documentos, y 20 de
  los que caducan. Las anotaciones de un documento, de 100 en 100.
- Un modelo se busca según se escribe, tras un cuarto de segundo sin pulsar nada. Son datos comunes, así
  que las palabras pueden ir en la dirección de la petición, que además no se registra (`FND-R005`).
- Los coches de un cliente se piden dos veces, los activos y los archivados, y se enseñan en una sola
  lista. Los archivados salen cuando ya no quedan activos por ver.
- Si el cliente de un coche ya no existe, la ficha y el formulario del coche siguen como si no tuviera
  ninguno (`CUS-R006`).
- Al corregir un coche, un cliente o un documento solo se envía lo que ha cambiado: lo demás lo puede haber
  corregido otra persona mientras tanto. Si no ha cambiado nada, no se envía nada.
- Los coches de un documento se vinculan de uno en uno, después de guardar lo demás. Si falla a medias,
  repetirlo termina lo que falta.
- Dejar de compartir un documento y enviarlo a la papelera son dos peticiones seguidas: `DELETE` de
  `/sharing` y `PATCH`. Repetir la primera no es un fallo.
- Si al eliminar un documento, una anotación, un coche o un cliente el servidor responde `not_found`,
  otra persona se ha adelantado, y se da por hecho.
- Al corregir o borrar un cliente, y al eliminar un coche, se olvida lo que habían encontrado las
  búsquedas. Al volver a una se pide otra vez, y no sale lo que ya no existe.
- De lo que contesta el servidor mientras se prepara un documento solo se usa `preparation`: pudo salir
  antes de compartirlo o de enviarlo a la papelera.
- Justo antes de enviar un documento se vuelve a pedir `GET /document-settings`. Si la sesión ha
  terminado o el fichero ya no cabe, el servidor cortaría el envío a medias, y el navegador lo tomaría
  por un fallo de la red. También se lee el fichero entero, para saber si ha cambiado desde que se eligió:
  cada navegador falla a su manera, y ninguno lo dice.
- Un número se puede escribir con el punto de los miles. Si no se entiende, la web lo dice antes de
  enviarlo: «2.0» no son 20.
- Una fecha sin hora va y viene como `AAAA-MM-DD`, y se muestra tal cual: pasarla por la zona del
  dispositivo la movería un día. Si algo ha caducado lo dice el servidor, que sabe qué día es en el
  taller (`DOC-R018`).

## Tipos de la API

Se generan con `npm run api-types` a partir de `backend/tests/contract/openapi.json`, el esquema
congelado (`API-R001`), y se guardan en `src/lib/api-types.ts`. No se escriben a mano. La CI los
vuelve a generar y falla si no coinciden: así no se puede cambiar la API sin que la web se entere.

## Errores

`src/lib/api.ts` es el único sitio que habla con la API.

```ts
export type ErrorCode =
  | ApiErrorCode // los de los contratos de la API
  | 'no_connection' // no se ha llegado al servidor
  | 'unreadable_response' // ha respondido algo que no es de la API

export class ApiError extends Error {
  readonly code: ErrorCode
  readonly status: number | null
  readonly fields: readonly string[] // «alias», no «body.alias»
  readonly details: Readonly<Record<string, unknown>>
  readonly requestId: string | null
}
```

| Respuesta | Qué hace la web |
|---|---|
| 401 `unauthenticated` | Pide entrar encima de lo que haya (`WEB-R006`) |
| 403 `password_change_required` | Va a `/cuenta/contrasena` |
| 413 sin el formato de la API | Lo ha rechazado nginx. Se muestra como `file_too_large`, con el máximo vigente |
| 422 con `fields` | El mensaje va junto al campo, y el teclado se sitúa en él |
| 500 `internal_error` | El mensaje de error inesperado, con `request_id` |
| Un `code` que no se conoce | El mensaje que traiga |
| Cualquier otra | El mensaje del servidor |

Si el servidor no contesta en 30 segundos, es `no_connection`. No vale para subir un documento, que
puede tardar más.

Un documento se envía con `XMLHttpRequest`, porque `fetch` no dice cuánto se lleva enviado. Al cancelar o
salir de la pantalla, el envío se corta. Cuando ya ha salido entero no se ofrece cancelar: el servidor
puede haberlo guardado.

Nada se reintenta solo, salvo las consultas de la ficha de un documento pendiente.

## Sesión

```ts
export type SessionState =
  | { status: 'loading' }
  | { status: 'unreachable'; error: ApiError } // no se sabe si hay sesión: se ofrece repetir
  | { status: 'closed' }
  | { status: 'temporary_password'; session: Session }
  | { status: 'open'; session: Session }
  | { status: 'expired'; session: Session } // se pide entrar sin perder la pantalla
```

- La sesión es la cookie, que el navegador no deja leer a la web (`SEC-R002`). La web solo recuerda el
  nombre, el rol y el taller mientras está abierta.
- Si la sesión termina mientras se abre una pantalla, sus datos se piden al volver a entrar. Lo que ya
  había llegado no se pide otra vez: podría haber un formulario a medias (`WEB-R006`).
- Al salir de un formulario con cambios, o con una foto sin guardar, se pregunta, también al recargar o
  cerrar la pestaña. Con la sesión terminada, al recargar no se pregunta: si ha entrado otra cuenta,
  quedarse en la página le dejaría ver los datos de la anterior.
- Salir recarga la página en `/entrar`, para vaciar la memoria. Si el navegador recupera una página
  anterior con el botón de volver, se comprueba la sesión antes de mostrarla (`WEB-R007`).

## El visor

`src/features/viewer/` es el único sitio que usa pdf.js (ADR-0023).

| Qué | Cómo |
|---|---|
| Cuándo se descarga | Al abrir el primer PDF. Una foto no lo necesita. No está en la página de inicio ni en la copia de la aplicación |
| Qué se pide del documento | Solo las partes que hacen falta, con `Range`. Nunca el fichero entero por adelantado. Una foto sí se pide entera |
| Quién lo pide | `src/lib/api.ts`, como todo lo demás, y se lo da a pdf.js. Así un corte o una sesión terminada se tratan igual que en el resto de la web |
| Copia temporal del navegador | No se usa (`no-store`): Chrome pediría las partes de una en una |
| Cuánto se espera | 30 segundos desde lo último que llegó |
| Letras, tablas de caracteres e iconos | Los que trae pdf.js, desde `/assets/pdfjs-<versión>/`. Nada de otros sitios (`WEB-R003`) |
| JavaScript del PDF, formularios y creación de código | Desactivados (`WEB-R010`) |
| Enlaces a internet | No se pueden pulsar |
| Política de contenido | La misma que ya hay. Si pdf.js pidiera ampliarla, no se amplía |
| Memoria | Diez páginas dibujadas como mucho, y ninguna con más de 5 millones de puntos. Al ampliar, lo que se ve se dibuja aparte |

- La página que se está viendo va en la entrada del historial, no en la dirección: así sigue al recargar.
- Las palabras que se marcan son las que el servidor señaló en los trozos encontrados (`is_match`). Así la
  web no repite sus reglas para plurales y tildes. Llegan en la memoria de la página, igual que los
  resultados (`WEB-R002`). Si se recarga, se pierden.
- Se resaltan sobre el texto de la página, sin cambiarlo. Un navegador que no sepa hacerlo abre igual por
  la página, sin el amarillo.
- Las páginas son texto para un lector de pantalla cuando el PDF lo lleva.

## Lo que se guarda en el dispositivo

| Dónde | Qué | Quién lo pone |
|---|---|---|
| Cookie `session` | La sesión | La API |
| Copia de la aplicación (*service worker*) | La página, los ficheros de la web y su letra. Ninguna respuesta de la API | La web |
| Copia del navegador | Las fotos de portada ya mostradas | El navegador, porque lo indica la API |
| `localStorage`, en `instalacion` | El nombre de la aplicación y las direcciones de su logo y su icono, que no son de nadie (`ADM-R006`). Solo lo usa `lib/installation.ts` | La web |

Nada más: no se usa `sessionStorage` ni `IndexedDB`, y `localStorage` solo para eso.

Las búsquedas viven en la memoria de la página mientras la sesión sigue abierta: lo que se buscó, lo que
llegó y la altura a la que se estaba. En la entrada del historial solo va un número, para saber cuál es
la suya (`WEB-R002`). Al subir un documento desde la ficha de un coche o desde una categoría, en ella va
su identificador: así sigue elegido si se recarga la página. Al explorar va lo elegido en «De quién».

La caja de búsqueda lleva `autocomplete="off"` y `spellcheck="false"`: sin ellos, el navegador apuntaría
lo escrito para sugerirlo, o lo mandaría a su corrector.

La copia de la aplicación no atiende ninguna dirección que empiece por `/api/`. Si lo hiciera, al abrir
un PDF en otra pestaña aparecería la web en su lugar.

La página se pide siempre al servidor, y la copia solo se usa si no contesta en 5 segundos. Así, al
abrir la web después de instalar una versión nueva sale la nueva (AC-111), y sin servidor se ve el
aviso de que no hay conexión en vez del error del navegador (AC-203). Se guarda una sola página para
todas las direcciones: no queda apuntado qué coches o documentos se han visto.

## La foto de portada

`src/lib/cover-photo.ts` prepara lo que se envía:

```ts
export interface Crop {
  // En píxeles de la foto, ya girada
  x: number
  y: number
  width: number
  height: number
}

/** Si ya es 4:3 en horizontal, con el 1 % de margen que admite el servidor (VEH-R010). */
export function needsCrop(width: number, height: number): boolean
/** El mayor recorte 4:3, centrado. */
export function centeredCrop(width: number, height: number): Crop
/** Un JPG de 1.200 × 900 como mucho. No amplía una más pequeña. */
export function toCoverPhoto(photo: ImageBitmap, crop: Crop): Promise<Blob>

/** Abre la foto ya girada. Si el navegador no sabe, falla con el mensaje que hay que mostrar. */
export function openPhoto(file: Blob): Promise<ImageBitmap>
/** Mover y ampliar. Ninguna deja que el recorte se salga de la foto. */
export function moveCrop(photo: Size, crop: Crop, by: Point): Crop
export function zoomCrop(photo: Size, crop: Crop, zoom: number, around?: Point): Crop
export function dragCrop(photo: Size, crop: Crop, frame: Size, before: Grip, after: Grip): Crop
export function zoomOf(photo: Size, crop: Crop): number
```

- Es una imagen dibujada de nuevo, así que no lleva ningún dato de la original. Lo transparente queda
  blanco.
- Se guarda con calidad 0,85. En el peor caso, puro ruido, pesa 800 KB: siempre cabe en el megabyte que
  admite el servidor. Con 0,9, Firefox puede llegar a 2 MB.
- Se amplía hasta 4 veces.

## nginx

| Dirección | `Cache-Control` | Por qué |
|---|---|---|
| `/assets/…` | `public, max-age=31536000, immutable` | Su nombre cambia con su contenido |
| Lo demás de la web | `no-cache` | Para que una versión nueva se use al abrirla otra vez |

Las páginas de la web llevan además `Content-Security-Policy`:

```
default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self';
img-src 'self' blob:; connect-src 'self'; manifest-src 'self'; worker-src 'self';
form-action 'self'; base-uri 'none'; frame-ancestors 'none'
```

- El navegador impide así cargar algo de otro sitio o ejecutar código que se haya colado en un texto,
  aunque fallara lo demás (`WEB-R003`, `WEB-R004`).
- `blob:` es para enseñar la foto que se está encuadrando y las que se ven en el visor.
- No se aplica a `/api/`, que ya pone la suya a cada fichero.
- Siguen también las cabeceras que ya había. En nginx, añadir una en un apartado quita las heredadas:
  hay que repetirlas, y una prueba lo comprueba.

- nginx comprime la página, el código y los estilos, pero nunca las respuestas de la API: comprimir
  datos privados junto a algo que elige otro permite adivinarlos por el tamaño.

## Organización del código

```
frontend/
├── e2e/                    # recorridos completos con Playwright
└── src/
    ├── app/                # direcciones, sesión y marco común
    ├── features/           # session, vehicles, search, documents, viewer, annotations, explore, customers
    ├── components/         # botones, campos, etiqueta de llavero, avisos
    └── lib/                # API, tipos, foto y formatos
```

Una carpeta de `features/` no usa nada de otra. Lo que necesitan dos va a `components/` o a `lib/`.
Lo comprueba ESLint, como `import-linter` en el servidor.

## Órdenes

| Orden | Qué hace |
|---|---|
| `npm run api-types` | Genera los tipos de la API |
| `npm run test` | Pruebas de funciones y componentes |
| `npm run e2e` | Recorridos completos, contra una instalación en marcha con datos inventados |
| `npm run lint`, `typecheck` y `build` | Lo que ya hacían |

Los recorridos se ajustan con variables de entorno:

| Variable | Qué es |
|---|---|
| `E2E_BASE_URL` | La dirección de la web. Si falta, `http://127.0.0.1:8080` |
| `E2E_USERNAME` y `E2E_PASSWORD` | Una cuenta `admin` de esa instalación, para crear talleres inventados |
| `E2E_CHANNEL` | `chrome` usa el que ya está instalado |
| `E2E_BROWSERS` | `all` añade Firefox y el motor de Safari, que pide `SESSION_COOKIE_SECURE=false` si no hay HTTPS |

La CI los hace con Chrome, en tamaño de móvil y de ordenador.

## Eventos

Ninguno.
