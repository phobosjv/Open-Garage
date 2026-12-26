import { screen, waitFor, within } from '@testing-library/react'
import { expect, test } from 'vitest'

import { aPage, aSession, anAccount, failure, fakeApi, ok, unreachable } from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const LIST = 'GET /accounts?limit=50&offset=0'
const CREATE = 'POST /accounts'
const PASSWORD = 'k7mf-q2xr-9hdt-w4pb'
const LOLA = anAccount({ id: 'lola', username: 'lola', role: 'user', must_change_password: true })
const CREATED = {
  account: LOLA,
  temporary_password: PASSWORD,
  temporary_password_expires_at: '2027-01-02T10:00:00Z',
}
const OWNER = aSession({ account: { id: 'paco', username: 'paco', role: 'owner' } })

const button = (name: string) => screen.getByRole('button', { name })
const username = () => screen.getByLabelText<HTMLInputElement>('Usuario')
const role = (name: string) => screen.getByRole<HTMLInputElement>('radio', { name })
const invitation = () => screen.findByRole('region', { name: 'Invitación' })

type User = ReturnType<typeof renderApp>['user']

async function openForm(replies: Parameters<typeof fakeApi>[0] = {}) {
  const api = fakeApi({
    'GET /sessions/current': ok(OWNER),
    [LIST]: aPage([LOLA, anAccount()]),
    [CREATE]: ok(CREATED, 201),
    ...replies,
  })
  const opened = renderApp('/cuentas/nueva')
  await screen.findByLabelText('Usuario')
  return { api, ...opened }
}

async function create(user: User) {
  await user.type(username(), 'lola')
  await user.click(button('Crear cuenta'))
}

test('AC-006: añade una cuenta, ve la invitación y sale en la lista', async () => {
  const { api, user } = await openForm()
  await create(user)
  const card = await invitation()
  expect(api.sent.at(-1)).toEqual({ route: CREATE, body: { username: 'lola', role: 'user' } })
  expect(card.textContent).toContain('Usuario: lola')
  expect(card.textContent).toContain(`Contraseña temporal: ${PASSWORD}`)
  expect(document.activeElement).toBe(screen.getByRole('status'))
  expect(document.activeElement?.textContent).toBe('lola ya tiene cuenta en tu taller.')

  // AC-102: al salir no queda nada de la contraseña.
  await user.click(button('Ver las cuentas'))
  await screen.findByText('Contraseña temporal sin cambiar')
  expect(document.body.textContent).not.toContain(PASSWORD)
})

test('AC-007: antes de crearla explica qué podrá hacer quien sea responsable', async () => {
  const { api, user } = await openForm({
    [CREATE]: ok({ ...CREATED, account: { ...LOLA, role: 'owner' } }, 201),
  })
  const group = screen.getByRole('group', { name: 'Qué podrá hacer' })
  expect(group.textContent).toContain('llevar las cuentas')
  expect(group.textContent).toContain('Después no se puede cambiar')
  expect(role('Usar el taller').checked).toBe(true)
  await user.click(role('Ser responsable'))
  expect(role('Usar el taller').checked).toBe(false)
  await create(user)
  await invitation()
  expect(api.sent.at(-1)?.body).toEqual({ username: 'lola', role: 'owner' })
  expect(screen.getByRole('status').textContent).toContain('y es responsable')
})

test('AC-105: pulsar dos veces crea una sola', async () => {
  let answer: (response: Response) => void = () => {}
  const waiting = () => new Promise<Response>((resolve) => (answer = resolve))
  const { api, user } = await openForm({ [CREATE]: waiting })
  await create(user)
  await user.click(button('Creando…'))
  await user.type(username(), '{Enter}')
  answer(ok(CREATED, 201))
  await invitation()
  expect(api.sent.filter(({ route }) => route === CREATE)).toHaveLength(1)
})

test.each([
  [409, 'conflict', 'Ese nombre de usuario no está disponible'],
  [422, 'validation_error', 'El usuario lleva letras sin tilde, números, puntos o guiones'],
] as const)('AC-201 y AC-202: con un %d se dice junto al campo', async (status, code, message) => {
  const { user } = await openForm({
    [CREATE]: failure(status, code, message, { fields: ['body.username'] }),
  })
  await user.click(role('Ser responsable'))
  await create(user)
  await screen.findByText(message)
  expect(document.activeElement).toBe(username())
  expect(username().value).toBe('lola')
  expect(role('Ser responsable').checked).toBe(true)
  expect(screen.queryByRole('alert')).toBeNull()
})

test('AC-203: si se corta al crear, manda a mirarlo a la lista y no pierde lo escrito', async () => {
  const { user } = await openForm({ [CREATE]: unreachable })
  await create(user)
  const alert = await screen.findByRole('alert')
  expect(alert.textContent).toContain('No se sabe si ha llegado a crearse')
  const link = within(alert).getByRole('link', { name: 'Ver las cuentas' })
  expect(link.getAttribute('href')).toBe('/cuentas')
  expect(username().value).toBe('lola')
})

test('al salir a medias se pregunta; con la cuenta ya creada, no', async () => {
  const { user, path } = await openForm()
  await user.type(username(), 'lo')
  await user.click(button('Volver'))
  const question = await screen.findByRole('dialog', { name: '¿Salir sin guardar?' })
  await user.click(within(question).getByRole('button', { name: 'Seguir aquí' }))
  await user.click(button('Crear cuenta'))
  await invitation()
  await user.click(button('Volver'))
  await waitFor(() => expect(path()).toBe('/cuentas'))
})
