import { screen, waitFor, within } from '@testing-library/react'
import { expect, test } from 'vitest'

import type { AccountResponse, WorkshopResponse } from '../../lib/api-types'
import {
  aPage,
  aSession,
  aWorkshop,
  anAccount,
  anAdminSession,
  failure,
  fakeApi,
  ok,
  unreachable,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const CURRENT = 'GET /sessions/current'
const CHANGE = 'PATCH /workshops/taller-1'
const RESET = 'POST /accounts/paco/password-resets'
const PASSWORD = 'k7mf-q2xr-9hdt-w4pb'
const RESET_DONE = ok(
  { temporary_password: PASSWORD, temporary_password_expires_at: '2027-01-02T10:00:00Z' },
  201,
)

const button = (name: string) => screen.getByRole('button', { name })

interface Opened {
  workshop?: Partial<WorkshopResponse>
  owners?: AccountResponse[]
  replies?: Parameters<typeof fakeApi>[0]
}

async function openWorkshop({ workshop, owners = [anAccount()], replies = {} }: Opened = {}) {
  const shown = aWorkshop(workshop)
  const api = fakeApi({
    [CURRENT]: ok(anAdminSession()),
    [`GET /workshops/${shown.id}`]: ok(shown),
    [`GET /workshops/${shown.id}/owners?limit=50&offset=0`]: aPage(owners),
    ...replies,
  })
  const opened = renderApp(`/administracion/talleres/${shown.id}`)
  await screen.findByRole('heading', { name: shown.name })
  await screen.findAllByRole('listitem')
  return { api, ...opened }
}

test('AC-302: solo enseña su nombre, su estado y sus responsables', async () => {
  const { api } = await openWorkshop()
  expect(screen.getByRole('main').textContent).toBe(
    'Existe desde el 22 de diciembre de 2026.ResponsablespacoRestablecer contraseña',
  )
  expect(api.sent.map(({ route }) => route)).toEqual([
    CURRENT,
    'GET /workshops/taller-1',
    'GET /workshops/taller-1/owners?limit=50&offset=0',
  ])
  expect(document.title).toBe('Taller - Open Garage')
})

test('AC-003: le cambia el nombre', async () => {
  const { api, user } = await openWorkshop({
    replies: { [CHANGE]: ok(aWorkshop({ name: 'Motos Sol' })) },
  })
  await user.click(button('Más opciones'))
  await user.click(button('Cambiar el nombre'))
  const name = screen.getByLabelText<HTMLInputElement>('Nombre del taller')
  expect(name.value).toBe('Motos Luz')
  await user.clear(name)
  await user.type(name, 'Motos Sol')
  await user.click(button('Guardar'))
  await screen.findByRole('heading', { name: 'Motos Sol' })
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(screen.getByRole('status').textContent).toBe('Nombre cambiado.')
  expect(api.sent.at(-1)).toEqual({ route: CHANGE, body: { name: 'Motos Sol' } })
})

test('AC-201: un nombre ocupado se dice sin cerrar la ventana', async () => {
  const details = { fields: ['body.name'] }
  const taken = failure(409, 'conflict', 'Ya hay un taller con ese nombre', details)
  const { user } = await openWorkshop({ replies: { [CHANGE]: taken } })
  await user.click(button('Más opciones'))
  await user.click(button('Cambiar el nombre'))
  await user.click(button('Guardar'))
  await screen.findByText('Ya hay un taller con ese nombre')
  expect(screen.getByRole('dialog', { name: 'Cambiar el nombre' })).toBeTruthy()
})

test('AC-104 y AC-003: el propio no se desactiva, y su nombre nuevo sale ya en el inicio', async () => {
  const { id } = aSession().workshop
  const renamed = aWorkshop({ id, name: 'Taller Norte' })
  const { user, router } = await openWorkshop({
    workshop: { id, name: 'Taller Sur' },
    replies: { [`PATCH /workshops/${id}`]: ok(renamed) },
  })
  await user.click(button('Más opciones'))
  expect(screen.queryByRole('button', { name: 'Desactivar' })).toBeNull()
  await user.click(button('Cambiar el nombre'))
  await user.click(button('Guardar'))
  await screen.findByRole('heading', { name: 'Taller Norte' })
  await router.navigate('/')
  await screen.findByRole('button', { name: 'Menú' })
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Taller Norte')
})

test('AC-004: pregunta antes de desactivar, y se puede deshacer', async () => {
  const { api, user } = await openWorkshop({
    replies: { [CHANGE]: ok(aWorkshop({ is_active: false })) },
  })
  await user.click(button('Más opciones'))
  await user.click(button('Desactivar'))
  const question = screen.getByRole('dialog', { name: '¿Desactivar el taller?' })
  expect(question.textContent).toContain('Nadie de «Motos Luz» podrá entrar')
  expect(question.textContent).toContain('saldrá ahora mismo')
  expect(question.textContent).toContain('No se borra nada')
  expect(api.sent.some(({ route }) => route === CHANGE)).toBe(false)

  await user.click(within(question).getByRole('button', { name: 'Desactivar' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(api.sent.at(-1)).toEqual({ route: CHANGE, body: { is_active: false } })
  expect(document.activeElement?.textContent).toContain('Taller desactivado')
  // Una invitación a un taller cerrado no serviría para entrar.
  expect(screen.queryByRole('button', { name: 'Restablecer contraseña' })).toBeNull()

  api.reply(CHANGE, ok(aWorkshop()))
  await user.click(button('Reactivar'))
  await screen.findByText(/vuelve a estar activo/)
  expect(api.sent.at(-1)?.body).toEqual({ is_active: true })
  expect(button('Restablecer contraseña')).toBeTruthy()
})

test('al abrir uno desactivado lo dice, y si falla al reactivarlo también', async () => {
  const { user } = await openWorkshop({
    workshop: { is_active: false },
    replies: { [CHANGE]: unreachable },
  })
  expect(screen.getByText(/Este taller está desactivado/)).toBeTruthy()
  await user.click(button('Reactivar'))
  expect((await screen.findByRole('alert')).textContent).toContain('No hay conexión')
})

test('AC-005: restablece la contraseña de un responsable', async () => {
  const { api, user } = await openWorkshop({ replies: { [RESET]: RESET_DONE } })
  await user.click(button('Restablecer contraseña'))
  const question = screen.getByRole('dialog', { name: '¿Restablecer la contraseña de paco?' })
  expect(question.textContent).toContain('saldrá ahora mismo de todos sus dispositivos')
  expect(api.sent.some(({ route }) => route === RESET)).toBe(false)

  await user.click(within(question).getByRole('button', { name: 'Restablecer' }))
  const done = await screen.findByRole('dialog', { name: 'Contraseña restablecida' })
  expect(done.textContent).toContain(PASSWORD)
  // El teclado no empieza en «Cerrar»: pulsarlo dos veces perdería la contraseña.
  expect(document.activeElement).toBe(within(done).getByText(/Contraseña temporal/))

  await user.click(within(done).getByRole('button', { name: 'Cerrar' }))
  expect(document.body.textContent).not.toContain(PASSWORD)
  expect(screen.getByRole('listitem').textContent).toContain('Contraseña temporal sin cambiar')
})

test('si no se puede restablecer, lo dice en la pregunta y no cambia nada', async () => {
  const { user } = await openWorkshop({ replies: { [RESET]: unreachable } })
  await user.click(button('Restablecer contraseña'))
  await user.click(button('Restablecer'))
  expect((await screen.findByRole('alert')).textContent).toContain('No hay conexión')
  expect(screen.getByRole('listitem').textContent).not.toContain('temporal')
})

test('de cada responsable dice cómo está, y solo se restablece a quien puede entrar', async () => {
  await openWorkshop({
    owners: [
      anAccount({ must_change_password: true }),
      anAccount({ id: 'marta', username: 'marta', is_active: false, must_change_password: true }),
    ],
  })
  expect(screen.getAllByRole('listitem').map((row) => row.textContent)).toEqual([
    'pacoContraseña temporal sin cambiarRestablecer contraseña',
    'martaCuenta desactivada',
  ])
})

test('un taller que no existe lo dice', async () => {
  fakeApi({
    [CURRENT]: ok(anAdminSession()),
    'GET /workshops/no-existe': failure(404, 'not_found', 'No se encontró el taller'),
  })
  renderApp('/administracion/talleres/no-existe')
  expect((await screen.findByRole('alert')).textContent).toContain('No se encontró el taller')
})
