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

## Ruta nueva

`GET /workshops/{id}`, que se añade para la pantalla de un taller. Es de `identity`, y está en
[`identity_contracts.md`](identity_contracts.md).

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
│   ├── admin/              # administración y talleres
│   └── accounts/           # las cuentas de tu taller
├── components/             # la invitación y el campo de usuario, que usan los dos
└── lib/                    # invitationText y las llamadas a la API
```

## Eventos

Ninguno. Lo que se hace queda anotado en `audit_log`, como ya hace `identity` (`IDN-R013`).
