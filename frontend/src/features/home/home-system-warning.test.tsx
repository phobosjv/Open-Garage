import { screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import type { Role, SystemStatusResponse } from '../../lib/api-types'
import { dayAndTimeOf } from '../../lib/dates'
import {
  aSession,
  anAdminSession,
  fakeApi,
  HOME_VEHICLES,
  ok,
  unreachable,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'
import { VERSION } from '../../version'

afterEach(() => void vi.unstubAllGlobals())

const CURRENT = 'GET /sessions/current'
const STATUS = 'GET /system-status'
const QUEUE = 'GET /jobs/summary'
const GB = 1024 * 1024 * 1024
const BEAT = '2026-12-31T13:02:00Z'
const LINK = 'Ver el estado del sistema'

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

const STOPPED_WORKER = `No se están preparando los documentos: el servicio está parado desde el ${dayAndTimeOf(BEAT)}.`

function openHome(status: Response | (() => never)) {
  const api = fakeApi({ [CURRENT]: ok(anAdminSession()), [STATUS]: status })
  return { api, ...renderApp('/') }
}

/** El inicio ya ha pedido todo lo suyo. */
async function homeIsLoaded(api: ReturnType<typeof fakeApi>) {
  await waitFor(() => {
    const routes = api.sent.map(({ route }) => route)
    expect(routes).toContain(STATUS)
    expect(routes).toContain(HOME_VEHICLES)
  })
  await screen.findByRole('heading', { name: 'Tus coches' })
}

test('AC-101 y AC-402: el aviso dice lo primero que va mal y lleva al estado', async () => {
  const services = [
    { name: 'worker', state: 'stopped', last_seen_at: BEAT },
    { name: 'copias', state: 'never_seen', last_seen_at: null },
  ]
  const { api, user, path } = openHome(ok(aStatus({ services })))
  const warning = await screen.findByRole('alert')
  expect(warning.textContent).toBe(`${STOPPED_WORKER} Y 1 cosa más.${LINK}`)
  api.reply(QUEUE, ok({ pending: 0, running: 0, done: 0, failed: 0, failures: [] }))
  await user.click(screen.getByRole('link', { name: LINK }))
  await screen.findByRole('heading', { name: 'Estado del sistema', level: 1 })
  expect(path()).toBe('/administracion/estado')
  const top = (await screen.findAllByRole('alert'))[0]!
  expect(top.textContent).toContain(STOPPED_WORKER)
})

test('AC-104: poco espacio avisa', async () => {
  const disks = [
    { holds: ['documents'], state: 'low', free_bytes: 4 * GB, total_bytes: 80 * GB },
    { holds: ['database', 'backups'], state: 'ok', free_bytes: 40 * GB, total_bytes: 80 * GB },
  ]
  openHome(ok(aStatus({ disks })))
  const warning = await screen.findByRole('alert')
  expect(warning.textContent).toBe(
    `Queda poco espacio en el disco de los documentos: 4 GB libres.${LINK}`,
  )
})

test('AC-105: versiones distintas avisa', async () => {
  openHome(ok(aStatus({ version: '2026.12.30' })))
  const warning = await screen.findByRole('alert')
  expect(warning.textContent).toBe(
    `La web y el servidor no son de la misma versión: hay que terminar la actualización.${LINK}`,
  )
})

test('AC-001 y AC-109: si todo va bien no hay aviso, y no se pregunta por la cola', async () => {
  const { api } = openHome(ok(aStatus()))
  await homeIsLoaded(api)
  expect(screen.queryByRole('alert')).toBeNull()
  expect(api.sent.map(({ route }) => route)).not.toContain(QUEUE)
})

test('AC-202: sin respuesta del servidor, el inicio no avisa de nada', async () => {
  const { api } = openHome(unreachable)
  await homeIsLoaded(api)
  expect(screen.queryByRole('alert')).toBeNull()
})

test.each<Role>(['owner', 'user'])('AC-301: a %s ni se le avisa ni se pregunta', async (role) => {
  const account = { id: 'lola', username: 'lola', role }
  const api = fakeApi({ [CURRENT]: ok(aSession({ account })) })
  renderApp('/')
  await screen.findByRole('heading', { name: 'Tus coches' })
  expect(api.sent.map(({ route }) => route)).not.toContain(STATUS)
  expect(screen.queryByRole('alert')).toBeNull()
})
