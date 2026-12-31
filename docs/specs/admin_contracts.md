# Contratos — `admin`

> **Fuente de verdad** (`API-R001`). Añadir es posible; cambiar o quitar, no.

Qué muestra cada pantalla, en [`admin_spec.md`](admin_spec.md). Lo común a toda la web, como los errores y
la sesión, en [`web_contracts.md`](web_contracts.md).

## Direcciones

| Dirección | Pantalla | Quién |
|---|---|---|
| `/administracion` | Lo que se puede administrar | `admin` |
| `/administracion/talleres` | Los talleres | `admin` |
| `/administracion/talleres/nuevo` | Crear un taller | `admin` |
| `/administracion/talleres/:id` | Un taller | `admin` |
| `/administracion/copias` | Copias de seguridad, en [`ops_contracts.md`](ops_contracts.md#web) | `admin` |
| `/administracion/nombre-y-logo` | El nombre de la aplicación y su logo (parte 3) | `admin` |
| `/cuentas` | Las cuentas de tu taller | `owner`, `admin` |
| `/cuentas/nueva` | Añadir una cuenta | `owner`, `admin` |
| `/manual-de-administracion.pdf` | El manual, tal cual. No es una pantalla | Lo enlaza `/administracion` |

- Con otro rol se ve «Esta página no existe», sin preguntar nada al servidor. Quien decide sigue siendo él
  (`WEB-R001`).
- El manual no exige sesión, igual que el de uso: no lleva ningún dato de nadie.
- La invitación no tiene dirección propia. Sale en la pantalla que la ha creado y desaparece al salir de
  ella, también al recargar (`ADM-R001`).

## Qué usa cada pantalla

Todas bajo `/api/v1`.

| Pantalla | Rutas |
|---|---|
| Talleres | `GET /workshops` |
| Crear un taller | `POST /workshops` |
| Un taller | `GET` y `PATCH /workshops/{id}`, `GET /workshops/{id}/owners`, `POST /accounts/{id}/password-resets` |
| Las cuentas de tu taller | `GET /accounts`, `PATCH /accounts/{id}`, `POST /accounts/{id}/password-resets` |
| Añadir una cuenta | `POST /accounts` |
| Nombre y logo | `GET` y `PATCH /installation`, `PUT` y `DELETE /installation/logo` |
| Todas, también antes de entrar | `GET /installation`, y las imágenes de `logo_url` e `icon_url` |

## Ruta nueva

`GET /workshops/{id}`, que se añade para la pantalla de un taller. Es de `identity`, y está en
[`identity_contracts.md`](identity_contracts.md).

## Rutas de la parte 3

Las del nombre y el logo, de `identity`, en [`identity_contracts.md`](identity_contracts.md). Las de
leerlos no exigen sesión (ADR-0026).

## El nombre y el logo en la web

```ts
export interface Installation {
  name: string
  logoUrl: string | null
  iconUrl: string | null
}

/** El que ha llegado; si aún no, el que recuerda el dispositivo; si tampoco, «Open Garage» (ADM-R006). */
export function useInstallation(): Installation

/** El logo de Open Garage y su icono, que lleva la web: salen cuando no hay logo propio (ADR-0027). */
export const OPEN_GARAGE_LOGO = '/logo-open-garage.png'
export const OPEN_GARAGE_ICON = '/icons/icon-192.png'

/** El logo elegido, reducido a 512 px de lado como mucho y en PNG. Falla si no se puede abrir. */
export function logoPngOf(file: File): Promise<Blob>
```

- Se pide una vez al abrir la web y otra al cambiarlo desde «Nombre y logo». No hace falta sesión.
- Lo recuerda en `localStorage`: el nombre y las dos direcciones, que no son de nadie.
- `logoUrl` e `iconUrl` valen `null` si no hay logo propio. Entonces la entrada y la cabecera enseñan
  `OPEN_GARAGE_LOGO`.
- El icono de la pestaña es el `<link rel="icon">` de la página. Con logo propio, apunta a `iconUrl`;
  sin él, a `OPEN_GARAGE_ICON`.
- `tabTitleOf` y la invitación toman el nombre de aquí. `invitationText` no cambia de forma.
- `logoPngOf` admite PNG, JPG y WebP. Abre la imagen con el navegador, la dibuja en un `canvas` y la
  saca en PNG, con su transparencia. No la agranda.

## La invitación

```ts
export interface Invitation {
  username: string
  temporaryPassword: string
  expiresAt: string // fecha de la API, en UTC
}

/** Lo que se copia o se envía. Sin `address` si solo sirve en el propio equipo. */
export function invitationText(invitation: Invitation, address: string | null): string
```

- `address` es el origen de la página, como `https://taller.ejemplo`. Es `null` con `localhost`,
  `127.0.0.1` y `[::1]`.
- La fecha lleva también la hora, en la del dispositivo: quien lo intentara más tarde ese mismo día no
  sabría por qué no puede entrar.
- «Copiar» usa `navigator.clipboard`, y «Enviar», `navigator.share`. Los dos exigen HTTPS o el propio
  equipo. El que no exista no se ofrece.
- Cerrar el menú de compartir sin elegir nada no es un error.

## Lo que hay que saber

- Los talleres, sus responsables y las cuentas de un taller se piden de 50 en 50, con «Ver más».
- Si al crear algo el servidor no contesta, o contesta algo que no es de la API, puede haberse creado. Al
  restablecer una contraseña no hace falta avisar: repetirlo da otra que también vale.
- Si el `admin` le cambia el nombre a su propio taller, el inicio lo enseña ya, sin volver a preguntar
  quién es.

## Organización del código

```
frontend/src/
├── features/
│   ├── admin/              # administración, talleres, y nombre y logo
│   └── accounts/           # las cuentas de tu taller
├── components/             # la invitación y el campo de usuario, que usan los dos
└── lib/                    # invitationText, la instalación, logoPngOf y las llamadas a la API
```

`lib/app-name.ts` deja de tener el nombre escrito: lo toma de la instalación.

## Eventos

Ninguno. Lo que se hace queda anotado en `audit_log`, como ya hace `identity` (`IDN-R013`).
