import { screen, within } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import type { QueueResponse, Role, SystemStatusResponse } from '../../lib/api-types'
import { dayAndTimeOf } from '../../lib/dates'
import { aSession, anAdminSession, failure, fakeApi, ok, unreachable } from '../../test/fake-api'
import { renderApp } from '../../test/render-app'
import { VERSION } from '../../version'

afterEach(() => void vi.unstubAllGlobals())

const PAGE = '/administracion/estado'
const CURRENT = 'GET /sessions/current'
const STATUS = 'GET /system-status'
const QUEUE = 'GET /jobs/summary'
const RETRY = 'POST /jobs/retries'
const GB = 1024 * 1024 * 1024
const BEAT = '2026-12-31T13:02:00Z'
const ALL_PLACES = 'La base de datos, los documentos y las copias'

function aStatus(changes: Partial<SystemStatusResponse> = {}): SystemStatusResponse {
  return {
    version: VERSION,
    database: { revision: '0015', up_to_date: true },
    disks: [
      {
        holds: ['database', 'documents', 'backups'],
        state: 'ok',
        free_bytes: 40 * GB,
        total_bytes: 80 * GB,
      },
    ],
    services: [
      { name: 'worker', state: 'running', last_seen_at: BEAT },
      { name: 'copias', state: 'running', last_seen_at: BEAT },
    ],
    ...changes,
  }
}

function aQueue(changes: Partial<QueueResponse> = {}): QueueResponse {
  return { pending: 3, running: 1, done: 128, failed: 0, failures: [], ...changes }
}

const STOPPED = aStatus({
  services: [
    { name: 'worker', state: 'stopped', last_seen_at: BEAT },
    { name: 'copias', state: 'running', last_seen_at: BEAT },
  ],
})

function openPage(replies: Record<string, Response> = {}) {
  const api = fakeApi({
    [CURRENT]: ok(anAdminSession()),
    [STATUS]: ok(aStatus()),
    [QUEUE]: ok(aQueue()),
    ...replies,
  })
  return { api, ...renderApp(PAGE) }
}

const heading = () => screen.findByRole('heading', { name: 'Estado del sistema', level: 1 })
const read = (name: string) => screen.getByText(name).nextElementSibling?.textContent
const problems = () => screen.getAllByRole('alert')[0]!

test('AC-401: «Administración» lleva al estado del sistema', async () => {
  fakeApi({ [CURRENT]: ok(anAdminSession()), [STATUS]: ok(aStatus()), [QUEUE]: ok(aQueue()) })
  const { user, path } = renderApp('/administracion')
  await user.click(await screen.findByRole('link', { name: /^Estado del sistema/ }))
  await heading()
  expect(path()).toBe(PAGE)
})

test('AC-001: todo bien, y arriba no hay nada que vaya mal', async () => {
  openPage()
  await screen.findByText(ALL_PLACES)
  expect(read(ALL_PLACES)).toBe('40 GB libres de 80 GB')
  expect(read('Pendientes')).toBe('3')
  expect(read('En curso')).toBe('1')
  expect(read('Fallidos')).toBe('0')
  expect(read('Preparar documentos')).toBe('En marcha')
  expect(read('Copias de seguridad')).toBe('En marcha')
  expect(read('Servidor')).toBe(VERSION)
  expect(read('Web')).toBe(VERSION)
  expect(screen.getByText('Base de datos al día.')).toBeTruthy()
  expect(problems().textContent).toBe('')
  const titles = screen.getAllByRole('heading', { level: 2 }).map(({ textContent }) => textContent)
  expect(titles).toEqual(['Espacio', 'Documentos por preparar', 'Servicios', 'Versión'])
})

test('AC-002: reintenta los fallidos y enseña la cola que devuelve', async () => {
  const failures = [
    { reason: 'damaged', count: 1 },
    { reason: 'storage_full', count: 1 },
  ]
  const { api, user } = openPage({
    [QUEUE]: ok(aQueue({ failed: 2, failures })),
    [RETRY]: ok(aQueue({ pending: 5 })),
  })
  const reasons = await screen.findByRole('list', { name: 'Por qué fallaron' })
  expect(
    within(reasons)
      .getAllByRole('listitem')
      .map(({ textContent }) => textContent),
  ).toEqual(['El fichero está dañado: 1', 'No quedaba espacio: 1'])
  await user.click(screen.getByRole('button', { name: 'Reintentar los fallidos' }))
  expect(await screen.findByRole('status')).toHaveProperty(
    'textContent',
    'Los que fallaron han vuelto a la cola.',
  )
  expect(api.sent.filter(({ route }) => route === RETRY)).toHaveLength(1)
  expect(read('Pendientes')).toBe('5')
  expect(read('Fallidos')).toBe('0')
  expect(screen.queryByRole('list', { name: 'Por qué fallaron' })).toBeNull()
  expect(screen.getByRole('button', { name: 'Reintentar los fallidos' })).toHaveProperty(
    'disabled',
    true,
  )
})

test('AC-002: sin fallidos, «Reintentar los fallidos» no se puede pulsar', async () => {
  openPage()
  const retry = await screen.findByRole('button', { name: 'Reintentar los fallidos' })
  expect(retry).toHaveProperty('disabled', true)
})

test('AC-101: un servicio parado sale arriba y en su sitio', async () => {
  openPage({ [STATUS]: ok(STOPPED) })
  await screen.findByText('Preparar documentos')
  expect(read('Preparar documentos')).toBe(`Parado desde el ${dayAndTimeOf(BEAT)}`)
  expect(problems().textContent).toBe(
    `No se están preparando los documentos: el servicio está parado desde el ${dayAndTimeOf(BEAT)}.`,
  )
})

test('AC-103: dos discos, cada uno con lo que guarda', async () => {
  const disks = [
    { holds: ['database', 'documents'], state: 'ok', free_bytes: 40 * GB, total_bytes: 80 * GB },
    { holds: ['backups'], state: 'ok', free_bytes: 900 * GB, total_bytes: 1000 * GB },
  ]
  openPage({ [STATUS]: ok(aStatus({ disks })) })
  await screen.findByText('La base de datos y los documentos')
  expect(read('La base de datos y los documentos')).toBe('40 GB libres de 80 GB')
  expect(read('Las copias')).toBe('900 GB libres de 1000 GB')
})

test('AC-105: versiones distintas', async () => {
  openPage({ [STATUS]: ok(aStatus({ version: '2026.12.30' })) })
  await screen.findByText('Servidor')
  expect(read('Servidor')).toBe('2026.12.30')
  expect(read('Web')).toBe(VERSION)
  const different =
    'La web y el servidor no son de la misma versión: hay que terminar la actualización.'
  expect(problems().textContent).toBe(different)
  expect(screen.getAllByText(different)).toHaveLength(2)
})

test('la base de datos que no está al día lo dice', async () => {
  openPage({ [STATUS]: ok(aStatus({ database: { revision: '0014', up_to_date: false } })) })
  const text = 'La base de datos no está al día: hay que terminar la actualización.'
  expect(await screen.findByText(text)).toBeTruthy()
})

test('AC-109: un documento que falla sale aquí, pero arriba no hay nada que vaya mal', async () => {
  const failures = [{ reason: 'protected', count: 1 }]
  openPage({ [QUEUE]: ok(aQueue({ failed: 1, failures })) })
  expect(await screen.findByText('El PDF tiene contraseña: 1')).toBeTruthy()
  expect(problems().textContent).toBe('')
})

test('AC-201: sin el disco de las copias', async () => {
  const disks = [
    { holds: ['database', 'documents'], state: 'ok', free_bytes: 40 * GB, total_bytes: 80 * GB },
    { holds: ['backups'], state: 'missing', free_bytes: null, total_bytes: null },
  ]
  const services = [
    { name: 'worker', state: 'running', last_seen_at: BEAT },
    { name: 'copias', state: 'unknown', last_seen_at: null },
  ]
  openPage({ [STATUS]: ok(aStatus({ disks, services })) })
  await screen.findByText('Las copias')
  expect(read('Las copias')).toBe('No se encuentra')
  expect(read('Copias de seguridad')).toBe('No se sabe: falta el disco de las copias')
  const items = within(problems()).getAllByRole('listitem')
  expect(items.map(({ textContent }) => textContent)).toEqual([
    'No se encuentra el disco de las copias.',
    'No se sabe si se están haciendo las copias de seguridad: falta el disco de las copias.',
  ])
})

test('AC-202: sin respuesta, lo dice, y se puede volver a mirar', async () => {
  const api = fakeApi({
    [CURRENT]: ok(anAdminSession()),
    [STATUS]: unreachable,
    [QUEUE]: ok(aQueue()),
  })
  const { user } = renderApp(PAGE)
  const notice = await screen.findByRole('alert')
  expect(notice.textContent).toMatch(/^No se ha podido mirar el estado\. No hay conexión/)
  api.reply(STATUS, ok(aStatus()))
  await user.click(within(notice).getByRole('button', { name: 'Volver a mirar' }))
  expect(await screen.findByText(ALL_PLACES)).toBeTruthy()
})

test('AC-403: al volver a mirar, el servicio sale en marcha y arriba ya no dice nada', async () => {
  const { api, user } = openPage({ [STATUS]: ok(STOPPED) })
  await screen.findByText('Preparar documentos')
  api.reply(STATUS, ok(aStatus()))
  const button = screen.getByRole('button', { name: 'Volver a mirar' })
  await user.click(button)
  await vi.waitFor(() => expect(read('Preparar documentos')).toBe('En marcha'))
  expect(problems().textContent).toBe('')
  // Lo que se ve no se va mientras se mira: el teclado sigue donde estaba.
  expect(document.activeElement).toBe(button)
})

test('al volver a mirar sin respuesta, lo dice y deja lo que había', async () => {
  const { api, user } = openPage({ [STATUS]: ok(STOPPED) })
  await screen.findByText('Preparar documentos')
  api.reply(STATUS, failure(500, 'internal_error'))
  await user.click(screen.getByRole('button', { name: 'Volver a mirar' }))
  await vi.waitFor(() => expect(screen.getAllByRole('alert')).toHaveLength(2))
  expect(read('Preparar documentos')).toBe(`Parado desde el ${dayAndTimeOf(BEAT)}`)
})

test.each<Role>(['owner', 'user'])('AC-301: para %s la pantalla no existe', async (role) => {
  const account = { id: 'lola', username: 'lola', role }
  const api = fakeApi({ [CURRENT]: ok(aSession({ account })) })
  renderApp(PAGE)
  await screen.findByRole('heading', { name: 'Esta página no existe' })
  expect(api.sent.map(({ route }) => route)).toEqual([CURRENT])
})
