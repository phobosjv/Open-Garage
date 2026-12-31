import { ApiError, toApiError } from './api'
import type { TemporaryPasswordResponse } from './api-types'
import { dayAndTimeOf } from './dates'
import { installation } from './installation'

/** Lo que necesita alguien para entrar por primera vez. No se guarda en ningún sitio (ADM-R001). */
export interface Invitation {
  username: string
  temporaryPassword: string
  /** Fecha de la API, en UTC. */
  expiresAt: string
}

export function invitationFor(username: string, password: TemporaryPasswordResponse): Invitation {
  return {
    username,
    temporaryPassword: password.temporary_password,
    expiresAt: password.temporary_password_expires_at,
  }
}

/** Lo que se copia o se envía. Sin `address` si solo sirve en el propio equipo. */
export function invitationText(invitation: Invitation, address: string | null): string {
  const { username, temporaryPassword, expiresAt } = invitation
  const lines = [
    installation.read().name,
    address,
    `Usuario: ${username}`,
    `Contraseña temporal: ${temporaryPassword}`,
    `Vale hasta el ${dayAndTimeOf(expiresAt)}. Al entrar, te pedirá elegir la tuya.`,
  ]
  return lines.filter((line) => line !== null).join('\n')
}

const THIS_DEVICE = ['localhost', '127.0.0.1', '[::1]']

/** La dirección de la web para los demás, o `null` si la que se está usando es la del propio equipo. */
export function addressForOthers({ origin, hostname }: Pick<Location, 'origin' | 'hostname'>) {
  return THIS_DEVICE.includes(hostname) ? null : origin
}

const MAYBE_CREATED =
  'No se sabe si ha llegado a crearse. Míralo en la lista antes de repetirlo; si está, restablece ' +
  'su contraseña.'

/**
 * El fallo de algo que crea una cuenta. Si el servidor no ha contestado puede haberla creado, con una
 * contraseña que ya no se verá: queda como `no_connection`, con lo que hay que hacer.
 */
export function creationError(cause: unknown): ApiError {
  const error = toApiError(cause)
  const isAnswered = error.code !== 'no_connection' && error.code !== 'unreadable_response'
  if (isAnswered) return error
  return new ApiError({ code: 'no_connection', message: MAYBE_CREATED, status: error.status })
}
