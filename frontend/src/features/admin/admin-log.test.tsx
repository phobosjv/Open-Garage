import { screen, within } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import { byText, type AdminAction } from '../../lib/admin-actions'
import type { Role } from '../../lib/api-types'
import { aPage, aSession, anAdminSession, fakeApi, ok } from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

afterEach(() => void vi.unstubAllGlobals())

const PAGE = '/administracion/registro'
const CURRENT = 'GET /sessions/current'
const FIRST = 'GET /admin-actions?limit=20&offset=0'
const SECOND = 'GET /admin-actions?limit=20&offset=20'

function anAction(n: number, changes: Partial<AdminAction> = {}): AdminAction {
  const minute = String(59 - (n % 60)).padStart(2, '0')
  return {
    id: `accion-${n}`,
    occurred_at: `2026-12-31T15:${minute}:00Z`,
    action: 'jobs.retried',
    actor: 'javier',
    target: null,
    target_gone: false,
    ...changes,
  }
}

const RESTORED = anAction(1, { action: 'backup.restored', target: '2026-12-31 03:00' })
const LOGO = anAction(2, { action: 'installation.logo_set' })
const DELETED = anAction(3, { action: 'category.deleted', actor: null, target_gone: true })

function openPage(first: Response) {
  const api = fakeApi({ [CURRENT]: ok(anAdminSession()), [FIRST]: first })
  return { api, ...renderApp(PAGE) }
}

const lines = () =>
  screen.getAllByRole('listitem').map((item) => {
    const [title, note] = item.querySelectorAll('p')
    return [title?.textContent, note?.textContent]
  })

test('AC-401: «Administración» enseña sus seis partes en orden, y lleva al registro', async () => {
  fakeApi({ [CURRENT]: ok(anAdminSession()), [FIRST]: aPage([RESTORED]) })
  const { user, path } = renderApp('/administracion')
  const list = await screen.findByRole('list')
  const titles = within(list)
    .getAllByRole('listitem')
    .map((item) => item.querySelector('p')?.textContent)
  expect(titles).toEqual([
    'Talleres',
    'Estado del sistema',
    'Copias de seguridad',
    'Nombre y logo',
    'Registro de administración',
    'Manual de administración',
  ])
  await user.click(screen.getByRole('link', { name: /^Registro de administración/ }))
  await screen.findByRole('heading', { name: 'Registro de administración', level: 1 })
  expect(path()).toBe(PAGE)
})

test('AC-005, AC-107 y AC-108: qué, sobre qué, quién y cuándo', async () => {
  openPage(aPage([RESTORED, LOGO, DELETED]))
  await screen.findByText('Restauró la copia del 2026-12-31 03:00')
  expect(lines()).toEqual([
    ['Restauró la copia del 2026-12-31 03:00', byText(RESTORED)],
    ['Puso otro logo', byText(LOGO)],
    ['Borró una categoría', byText(DELETED)],
  ])
  expect(byText(DELETED)).toMatch(/^El servidor, el /)
  // Solo se lee: ninguna línea se puede pulsar (SYS-R009). Son todas: no hay «Ver más».
  const list = screen.getByRole('list')
  expect(within(list).queryAllByRole('link')).toEqual([])
  expect(within(list).queryAllByRole('button')).toEqual([])
  expect(screen.queryByRole('button', { name: 'Ver más' })).toBeNull()
})

test('AC-111: de 20 en 20, con «Ver más» mientras queden', async () => {
  const actions = Array.from({ length: 25 }, (_, n) => anAction(n))
  const { api, user } = openPage(aPage(actions.slice(0, 20), 25))
  api.reply(SECOND, aPage(actions.slice(20), 25))
  await screen.findByText(byText(actions[0]!))
  expect(screen.getAllByRole('listitem')).toHaveLength(20)
  await user.click(screen.getByRole('button', { name: 'Ver más' }))
  await screen.findByText(byText(actions[24]!))
  expect(screen.getAllByRole('listitem')).toHaveLength(25)
  expect(screen.queryByRole('button', { name: 'Ver más' })).toBeNull()
  expect(api.sent.filter(({ route }) => route === SECOND)).toHaveLength(1)
})

test('sin nada anotado, lo dice', async () => {
  openPage(aPage([]))
  expect(await screen.findByText('Todavía no hay nada en el registro.')).toBeTruthy()
})

test('lo que escribió una persona sale como texto, nunca como código de la página', async () => {
  const name = '<img src=x onerror="alert(1)">'
  openPage(aPage([anAction(1, { action: 'workshop.created', target: name })]))
  expect(await screen.findByText(`Creó el taller «${name}»`)).toBeTruthy()
  expect(document.querySelector('img[src="x"]')).toBeNull()
})

test.each<Role>(['owner', 'user'])('AC-301: para %s la pantalla no existe', async (role) => {
  const account = { id: 'lola', username: 'lola', role }
  const api = fakeApi({ [CURRENT]: ok(aSession({ account })) })
  renderApp(PAGE)
  await screen.findByRole('heading', { name: 'Esta página no existe' })
  expect(api.sent.map(({ route }) => route)).toEqual([CURRENT])
})
