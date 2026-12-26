import { expect, test } from 'vitest'

import { ApiError } from './api'
import { addressForOthers, creationError, invitationText } from './invitations'

const INVITATION = {
  username: 'paco',
  temporaryPassword: 'k7mf-q2xr-9hdt-w4pb',
  // Sin zona horaria es la del dispositivo: la prueba vale en cualquiera.
  expiresAt: '2027-01-02T09:05:00',
}

test('AC-001: la invitación lleva la dirección, el usuario, la contraseña y hasta cuándo vale', () => {
  expect(invitationText(INVITATION, 'https://taller.ejemplo')).toBe(
    [
      'Open Garage',
      'https://taller.ejemplo',
      'Usuario: paco',
      'Contraseña temporal: k7mf-q2xr-9hdt-w4pb',
      'Vale hasta el 2 de enero, a las 09:05. Al entrar, te pedirá elegir la tuya.',
    ].join('\n'),
  )
})

test('AC-103: sin dirección, el resto va igual y sin un hueco', () => {
  const lines = invitationText(INVITATION, null).split('\n')
  expect(lines.slice(0, 2)).toEqual(['Open Garage', 'Usuario: paco'])
  expect(lines).toHaveLength(4)
})

test.each(['http://localhost:8090', 'http://127.0.0.1:8090', 'http://[::1]:8090'])(
  'AC-103: %s solo sirve en el propio equipo',
  (address) => expect(addressForOthers(new URL(address))).toBeNull(),
)

test('la dirección de los demás va sin la página en la que se está', () => {
  const page = new URL('https://taller.ejemplo:8443/administracion/talleres/nuevo')
  expect(addressForOthers(page)).toBe('https://taller.ejemplo:8443')
})

test.each([
  ['no_connection', null],
  ['unreadable_response', 504],
] as const)('AC-203: con %s puede haberse creado', (code, status) => {
  const error = creationError(new ApiError({ code, message: 'Otro', status }))
  expect(error.code).toBe('no_connection')
  expect(error.message).toContain('No se sabe si ha llegado a crearse')
})

test('si el servidor contesta que no, no se ha creado', () => {
  const taken = new ApiError({ code: 'conflict', message: 'Ese nombre está ocupado', status: 409 })
  expect(creationError(taken)).toBe(taken)
})
