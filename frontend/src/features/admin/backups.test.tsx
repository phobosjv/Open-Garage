import { act, fireEvent, screen, within } from '@testing-library/react'
import { afterEach, expect, onTestFinished, test, vi } from 'vitest'

import type { Role } from '../../lib/api-types'
import type { Backup, BackupRequest, BackupStatus } from '../../lib/backups'
import { dayAndTimeOf, dayOf } from '../../lib/dates'
import { aPage, aSession, anAdminSession, failure, fakeApi, ok } from '../../test/fake-api'
import { renderApp } from '../../test/render-app'
import { WATCH_MS } from './BackupsPage'

const CURRENT = 'GET /sessions/current'
const STATUS = 'GET /backup-status'
const LIST = 'GET /backups?limit=20&offset=0'
const TAKE = 'POST /backups'
const EXPORTED = 'GET /backup-exports/current'
const NO_EXPORT = failure(404, 'not_found', 'No hay ninguna exportación. Exporta una copia')
const RESTORE = 'POST /backups/20261226T020000Z-diaria/restorations'
const GB = 1024 ** 3

function aBackup(changes: Partial<Backup> = {}): Backup {
  return {
    id: '20261226T020000Z-diaria',
    label: '2026-12-26 03:00',
    origin: 'daily',
    bytes: 115_343_360,
    in_drive: false,
    expires_at: null,
    ...changes,
  }
}

function aStatus(changes: Partial<BackupStatus> = {}): BackupStatus {
  return {
    has_key: false,
    key_changed: false,
    free_bytes: 52 * GB,
    next_daily_at: '2026-12-27T02:00:00Z',
    last_backup: { id: aBackup().id, label: aBackup().label, bytes: aBackup().bytes },
    destination: {
      connected: false,
      folder: 'open-garage-exportaciones',
      last_upload_at: null,
      last_failure_at: null,
      last_failure_reason: null,
      remote_backups: [],
    },
    requests: [],
    last_failure: null,
    ...changes,
  }
}

function aRequest(changes: Partial<BackupRequest> = {}): BackupRequest {
  return {
    id: 'encargo-1',
    kind: 'backup',
    status: 'pending',
    reason: null,
    backup_id: null,
    requested_at: '2026-12-26T09:12:00Z',
    finished_at: null,
    ...changes,
  }
}

const button = (name: string) => screen.getByRole('button', { name })
const heading = () => screen.findByRole('heading', { name: 'Copias de seguridad' })
const progress = () => screen.getAllByRole('status').find((one) => one.querySelector('ul') !== null)

afterEach(() => void vi.unstubAllGlobals())

function openPage(replies: Parameters<typeof fakeApi>[0] = {}) {
  const api = fakeApi({
    [CURRENT]: ok(anAdminSession()),
    [STATUS]: ok(aStatus()),
    [LIST]: aPage([aBackup()]),
    [EXPORTED]: NO_EXPORT,
    ...replies,
  })
  return { api, ...renderApp('/administracion/copias') }
}

function withFakeTimers() {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  onTestFinished(() => void vi.useRealTimers())
}

const nextCheck = () => act(() => vi.advanceTimersByTimeAsync(WATCH_MS))

const LATE_MS = 200

/** Como la API de verdad: tarda en contestar, y lo cancelado no llega. */
function late(response: Response) {
  return async (sent?: RequestInit) => {
    await new Promise((resolve) => setTimeout(resolve, LATE_MS))
    if (sent?.signal?.aborted) throw new DOMException('Cancelada', 'AbortError')
    return response
  }
}

test('se llega desde «Administración»', async () => {
  fakeApi({
    [CURRENT]: ok(anAdminSession()),
    [STATUS]: ok(aStatus()),
    [LIST]: aPage([]),
    [EXPORTED]: NO_EXPORT,
  })
  const { user, path } = renderApp('/administracion')
  await user.click(await screen.findByRole('link', { name: /^Copias de seguridad/ }))
  await heading()
  expect(path()).toBe('/administracion/copias')
})

test('AC-401: dice la última copia y la próxima, el sitio, la clave y el destino', async () => {
  openPage()
  const read = (name: string) => screen.getByText(name).nextElementSibling?.textContent
  await screen.findByText('Última copia')
  expect(read('Última copia')).toBe('2026-12-26 03:00, 110 MB')
  expect(read('Próxima copia diaria')).toBe(dayAndTimeOf('2026-12-27T02:00:00Z'))
  expect(read('Espacio libre')).toBe('52 GB')
  expect(read('Clave de cifrado')).toBe('Falta. Sin ella no se puede exportar ni subir al destino')
  expect(read('Destino')).toBe('Sin conectar')
})

test.each([
  ['backup', 'storage_full', 'hacer una copia. No había sitio en el disco de las copias.'],
  [
    'otra',
    'motivo_nuevo',
    'hacer un encargo. Ha fallado por un motivo que esta web no conoce: motivo_nuevo.',
  ],
])('AC-401: dice el último fallo, también si no lo conoce (%s, %s)', async (kind, reason, text) => {
  const at = '2026-12-26T02:00:00Z'
  openPage({ [STATUS]: ok(aStatus({ last_failure: { kind, reason, at } })) })
  await screen.findByText(`El ${dayAndTimeOf(at)}, falló al ${text}`)
})

test('AC-401: la lista dice de dónde viene cada copia, su tamaño y cuándo se borra', async () => {
  const expiresAt = '2027-01-08T09:00:00Z'
  const before = { id: 'previa', label: '2026-12-25 10:00', origin: 'before_restore' }
  openPage({
    [LIST]: aPage([
      aBackup({ origin: 'manual', in_drive: true }),
      aBackup({ ...before, bytes: null, expires_at: expiresAt }),
      aBackup({ id: 'rara', label: '2026-12-24 03:00', origin: 'otra', bytes: 2 * GB }),
    ]),
  })
  const rows = await screen.findAllByText(/^2026-12-2\d \d\d:\d\d$/, { selector: 'p' })
  expect(rows.map((row) => row.nextElementSibling?.textContent)).toEqual([
    'Hecha a mano, 110 MB, también fuera',
    `Previa a restaurar. Se borra el ${dayOf(expiresAt)}`,
    'De otro tipo, 2 GB',
  ])
})

test('AC-003 y AC-403: pide una copia, la ve avanzar y, al terminar, encabeza la lista', async () => {
  withFakeTimers()
  const { api, user } = openPage({ [TAKE]: ok(aRequest(), 202) })
  await user.click(await screen.findByRole('button', { name: 'Hacer una copia ahora' }))
  await screen.findByText('Copia pedida. Saldrá la primera de la lista al terminar.')
  expect(progress()?.textContent).toBe('Hacer una copia: esperando su turno')
  expect(button('Hacer una copia ahora')).toHaveProperty('disabled', true)

  api.reply(STATUS, ok(aStatus({ requests: [aRequest({ status: 'running' })] })))
  await nextCheck()
  expect(progress()?.textContent).toBe('Hacer una copia: en marcha')

  const made = aBackup({ id: 'nueva', label: '2026-12-26 10:12', origin: 'manual' })
  api.reply(STATUS, ok(aStatus({ last_backup: { ...made } })))
  api.reply(LIST, late(aPage([made, aBackup()])))
  await nextCheck()
  await act(() => vi.advanceTimersByTimeAsync(LATE_MS))
  expect(progress()).toBeUndefined()
  const rows = screen.getAllByText(/^2026-12-26 /, { selector: 'p' })
  expect(rows.map((row) => row.textContent)).toEqual(['2026-12-26 10:12', '2026-12-26 03:00'])
  expect(button('Hacer una copia ahora')).toHaveProperty('disabled', false)

  const asked = api.sent.filter(({ route }) => route === STATUS).length
  await nextCheck()
  expect(api.sent.filter(({ route }) => route === STATUS)).toHaveLength(asked)
})

test('AC-402: la ventana avisa de todos los talleres y no deja pegar la fecha', async () => {
  const { api, user } = openPage({ [RESTORE]: ok(aRequest({ kind: 'restore' }), 202) })
  await user.click(await screen.findByRole('button', { name: 'Restaurar' }))
  const dialog = within(screen.getByRole('dialog', { name: 'Restaurar una copia' }))
  expect(dialog.getByText('todos los talleres').tagName).toBe('STRONG')
  const date = dialog.getByLabelText<HTMLInputElement>('Fecha y hora de la copia')
  expect(document.activeElement).toBe(date)
  expect(fireEvent.paste(date)).toBe(false)
  expect(fireEvent.drop(date)).toBe(false)

  await user.type(date, '2026-12-26 03:00')
  await user.type(dialog.getByLabelText('Tu contraseña'), 'una frase inventada')
  await user.click(dialog.getByRole('button', { name: 'Restaurar' }))
  await screen.findByText(/^Restauración pedida/)
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(api.sent.at(-1)).toEqual({
    route: RESTORE,
    body: { password: 'una frase inventada', confirmation: '2026-12-26 03:00' },
  })
  expect(progress()?.textContent).toBe('Restaurar una copia: esperando su turno')
})

test('AC-402: una fecha que no es la de la copia se dice junto al campo', async () => {
  const message = 'Escribe la fecha y la hora de la copia, como se ven en la lista'
  const details = { fields: ['body.confirmation'] }
  const { user } = openPage({ [RESTORE]: failure(422, 'validation_error', message, details) })
  await user.click(await screen.findByRole('button', { name: 'Restaurar' }))
  const dialog = within(screen.getByRole('dialog'))
  const date = dialog.getByLabelText('Fecha y hora de la copia')
  await user.type(date, '2026-12-25 03:00')
  await user.type(dialog.getByLabelText('Tu contraseña'), 'una frase inventada')
  await user.click(dialog.getByRole('button', { name: 'Restaurar' }))
  await dialog.findByText(message)
  expect(date.getAttribute('aria-invalid')).toBe('true')
  expect(document.activeElement).toBe(date)

  await user.click(dialog.getByRole('button', { name: 'Dejar los datos como están' }))
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('sin el disco de las copias lo dice, y se puede volver a intentar', async () => {
  const message = 'No se puede usar la carpeta de las copias. Mira si su disco está conectado.'
  const unusable = failure(503, 'service_unavailable', message, { reason: 'target_unavailable' })
  const { api, user } = openPage({ [STATUS]: unusable })
  await screen.findByText(message)
  api.reply(STATUS, ok(aStatus()))
  await user.click(button('Volver a intentarlo'))
  await screen.findByText('Última copia')
})

test.each<Role>(['owner', 'user'])('AC-301: para %s la pantalla no existe', async (role) => {
  const account = { id: 'lola', username: 'lola', role }
  const api = fakeApi({ [CURRENT]: ok(aSession({ account })) })
  renderApp('/administracion/copias')
  await screen.findByRole('heading', { name: 'Esta página no existe' })
  expect(api.sent.map(({ route }) => route)).toEqual([CURRENT])
})
