import { screen, waitFor, within } from '@testing-library/react'
import { expect, test } from 'vitest'

import type { AccountResponse } from '../../lib/api-types'
import {
  aPage,
  aSession,
  anAccount,
  anAdminSession,
  failure,
  fakeApi,
  ok,
  unreachable,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const CURRENT = 'GET /sessions/current'
const LIST = 'GET /accounts?limit=50&offset=0'
const CHANGE = 'PATCH /accounts/lola'
const RESET = 'POST /accounts/lola/password-resets'
const PASSWORD = 'k7mf-q2xr-9hdt-w4pb'
const RESET_DONE = ok(
  { temporary_password: PASSWORD, temporary_password_expires_at: '2027-01-02T10:00:00Z' },
  201,
)
/** Paco lleva el taller, y es quien mira. */
const PACO = anAccount()
const OWNER = aSession({ account: { id: 'paco', username: 'paco', role: 'owner' } })

const aColleague = (changes: Partial<AccountResponse> = {}) =>
  anAccount({ id: 'lola', username: 'lola', role: 'user', ...changes })

const button = (name: string) => screen.getByRole('button', { name })
const rowOf = (name: string) => screen.getByText(name).closest('li')!

interface Opened {
  accounts?: AccountResponse[]
  replies?: Parameters<typeof fakeApi>[0]
}

async function openAccounts({ accounts = [aColleague(), PACO], replies = {} }: Opened = {}) {
  const api = fakeApi({ [CURRENT]: ok(OWNER), [LIST]: aPage(accounts), ...replies })
  const opened = renderApp('/cuentas')
  await screen.findAllByRole('listitem')
  return { api, ...opened }
}

test('del menú a las cuentas, con lo que hay que saber de cada una', async () => {
  const accounts = [
    aColleague({ must_change_password: true }),
    aColleague({ id: 'luz', username: 'luz' }),
    aColleague({ id: 'marta', username: 'marta', role: 'owner', is_active: false }),
    PACO,
    aColleague({ id: 'rosa', username: 'rosa', is_active: false, must_change_password: true }),
  ]
  fakeApi({ [CURRENT]: ok(OWNER), [LIST]: aPage(accounts) })
  const { user } = renderApp()
  await user.click(await screen.findByRole('button', { name: 'Menú' }))
  expect(screen.queryByRole('link', { name: 'Administración' })).toBeNull()
  await user.click(screen.getByRole('link', { name: 'Cuentas de tu taller' }))
  const rows = await screen.findAllByRole('listitem')
  expect(rows.map((row) => row.textContent)).toEqual([
    'lolaContraseña temporal sin cambiarRestablecer contraseñaDesactivar',
    'luzRestablecer contraseñaDesactivar',
    'martaResponsable, desactivadaReactivar',
    'pacoTú, responsable',
    'rosaDesactivadaReactivar',
  ])
})

test('AC-104: ni la propia ni una de administración se pueden tocar', async () => {
  const owner = anAccount({ must_change_password: true })
  const admins = [
    anAccount({ id: 'ana', username: 'ana', role: 'admin' }),
    anAccount({ id: 'eva', username: 'eva', role: 'admin' }),
  ]
  await openAccounts({
    accounts: [...admins, owner],
    replies: { [CURRENT]: ok(anAdminSession()) },
  })
  expect(screen.getAllByRole('listitem').map((row) => row.textContent)).toEqual([
    'anaTú, cuenta de administración',
    'evaCuenta de administración',
    'pacoResponsable, contraseña temporal sin cambiarRestablecer contraseñaDesactivar',
  ])
})

test('AC-101: «Ver más» trae los siguientes', async () => {
  const { user } = await openAccounts({
    replies: {
      [LIST]: aPage([aColleague()], 2),
      'GET /accounts?limit=50&offset=1': aPage([aColleague(), PACO], 2),
    },
  })
  await user.click(button('Ver más'))
  await screen.findByText('paco')
  expect(screen.getAllByRole('listitem')).toHaveLength(2)
  expect(screen.queryByRole('button', { name: 'Ver más' })).toBeNull()
})

test.each(['/cuentas', '/cuentas/nueva'])(
  'AC-301: para quien no lleva el taller, %s no existe, y no se pregunta nada',
  async (path) => {
    const api = fakeApi({ [CURRENT]: ok(aSession()) })
    const { user } = renderApp(path)
    await screen.findByRole('heading', { name: 'Esta página no existe' })
    expect(api.sent.map(({ route }) => route)).toEqual([CURRENT])

    await user.click(screen.getByRole('link', { name: 'Ir al inicio' }))
    await user.click(await screen.findByRole('button', { name: 'Menú' }))
    expect(screen.queryByRole('link', { name: 'Cuentas de tu taller' })).toBeNull()
  },
)

test('AC-008: pregunta antes de desactivar, y se puede reactivar', async () => {
  const { api, user } = await openAccounts({
    replies: { [CHANGE]: ok(aColleague({ is_active: false })) },
  })
  await user.click(button('Desactivar'))
  const question = screen.getByRole('dialog', { name: '¿Desactivar la cuenta de lola?' })
  expect(question.textContent).toContain('saldrá ahora mismo')
  expect(question.textContent).toContain('Lo que ha hecho se queda en el taller')
  expect(api.sent.some(({ route }) => route === CHANGE)).toBe(false)

  await user.click(within(question).getByRole('button', { name: 'Desactivar' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(api.sent.at(-1)).toEqual({ route: CHANGE, body: { is_active: false } })
  expect(document.activeElement?.textContent).toBe('Cuenta desactivada. Ya no puede entrar.')
  expect(rowOf('lola').contains(document.activeElement)).toBe(true)
  expect(within(rowOf('lola')).getByText('Desactivada')).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Restablecer contraseña' })).toBeNull()

  api.reply(CHANGE, ok(aColleague()))
  await user.click(button('Reactivar'))
  await screen.findByText('Cuenta reactivada. Entra con la contraseña que tenía.')
  expect(document.activeElement).toBe(screen.getByRole('status'))
  expect(api.sent.at(-1)?.body).toEqual({ is_active: true })
  expect(screen.queryByText('Desactivada')).toBeNull()
})

test('si no se puede desactivar o reactivar, lo dice y no cambia nada', async () => {
  const rosa = aColleague({ id: 'rosa', username: 'rosa', is_active: false })
  const { user } = await openAccounts({
    accounts: [aColleague(), rosa],
    replies: {
      [CHANGE]: unreachable,
      'PATCH /accounts/rosa': failure(404, 'not_found', 'No está'),
    },
  })
  await user.click(button('Reactivar'))
  expect((await within(rowOf('rosa')).findByRole('alert')).textContent).toBe('No está')
  expect(within(rowOf('rosa')).getByText('Desactivada')).toBeTruthy()

  await user.click(button('Desactivar'))
  const question = screen.getByRole('dialog')
  await user.click(within(question).getByRole('button', { name: 'Desactivar' }))
  expect((await within(question).findByRole('alert')).textContent).toContain('No hay conexión')
  await user.click(within(question).getByRole('button', { name: 'Dejarla activa' }))
  expect(within(rowOf('lola')).queryByText('Desactivada')).toBeNull()
})

test('restablece una contraseña, y lo que se dijo al reactivarla ya no vale', async () => {
  const { user } = await openAccounts({
    accounts: [aColleague({ is_active: false }), PACO],
    replies: { [CHANGE]: ok(aColleague()), [RESET]: RESET_DONE },
  })
  await user.click(button('Reactivar'))
  await screen.findByText(/^Cuenta reactivada/)
  await user.click(button('Restablecer contraseña'))
  await user.click(button('Restablecer'))
  const done = await screen.findByRole('dialog', { name: 'Contraseña restablecida' })
  expect(done.textContent).toContain(`Usuario: lola`)
  expect(done.textContent).toContain(PASSWORD)

  await user.click(within(done).getByRole('button', { name: 'Cerrar' }))
  expect(document.body.textContent).not.toContain(PASSWORD)
  expect(within(rowOf('lola')).getByText('Contraseña temporal sin cambiar')).toBeTruthy()
  expect(screen.queryByText(/^Cuenta reactivada/)).toBeNull()
})

test('dos cambios a la vez no se pisan', async () => {
  const luz = aColleague({ id: 'luz', username: 'luz', is_active: false })
  const answers: ((response: Response) => void)[] = []
  const waiting = () => new Promise<Response>((resolve) => answers.push(resolve))
  const { user } = await openAccounts({
    accounts: [aColleague({ is_active: false }), luz],
    replies: { [CHANGE]: waiting, 'PATCH /accounts/luz': waiting },
  })
  for (const reactivate of screen.getAllByRole('button', { name: 'Reactivar' }))
    await user.click(reactivate)
  answers[1]!(ok({ ...luz, is_active: true }))
  answers[0]!(ok(aColleague()))
  await waitFor(() => expect(screen.queryByText('Desactivada')).toBeNull())
  expect(screen.queryByRole('button', { name: 'Reactivar' })).toBeNull()
})
