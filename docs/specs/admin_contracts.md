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

Es de `identity`, y al implementarla pasa a [`identity_contracts.md`](identity_contracts.md).

### `GET /api/v1/workshops/{workshop_id}`

Consultar un taller. Solo `admin`. **200**, un taller como los de la lista:

```json
{
  "id": "0d3b7c1e-93a4-4f0e-8a55-6b1f0c9e2d47",
  "name": "Taller Sur",
  "is_active": true,
  "created_at": "2026-12-22T10:00:00Z"
}
```

| Código | `error.code` | Cuándo |
|---|---|---|
| 403 | `permission_denied` | Lo pide quien no es `admin` |
| 404 | `not_found` | No existe |

No dice nada de lo que guarda el taller (`WKS-R005`, `ADM-R003`).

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
- La fecha se escribe en la hora del dispositivo.
- «Copiar» usa `navigator.clipboard`, y «Enviar», `navigator.share`. Los dos exigen HTTPS o el propio
  equipo. El que no exista no se ofrece.
- Cerrar el menú de compartir sin elegir nada no es un error.

## Organización del código

```
frontend/src/
├── features/
│   ├── admin/              # administración y talleres
│   └── accounts/           # las cuentas de tu taller
├── components/             # la invitación, que usan los dos
└── lib/                    # invitationText y las llamadas a la API
```

## Eventos

Ninguno. Lo que se hace queda anotado en `audit_log`, como ya hace `identity` (`IDN-R013`).
