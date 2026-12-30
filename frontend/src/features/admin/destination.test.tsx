import { act, screen, within } from '@testing-library/react'
import { afterEach, expect, onTestFinished, test, vi } from 'vitest'

import type { Backup, BackupRequest, BackupStatus } from '../../lib/backups'
import type { Destination } from '../../lib/destinations'
import { aPage, anAdminSession, failure, fakeApi, noContent, ok } from '../../test/fake-api'
import { renderApp } from '../../test/render-app'
import { WATCH_MS } from './BackupsPage'

// El destino: lo que hay allí, subir, traer y desconectar. Lo demás, en backups.test.tsx.

const CURRENT = 'GET /sessions/current'
const STATUS = 'GET /backup-status'
const LIST = 'GET /backups?limit=20&offset=0'
const EXPORTED = 'GET /backup-exports/current'
const UPLOAD = 'POST /backup-uploads'
const DISCONNECT = 'DELETE /backup-destination'
const DAILY = '20261226T020000Z-diaria'
const MANUAL = '20261225T101500Z-manual'
const FETCH = `POST /remote-backups/${DAILY}/fetches`
const GB = 1024 ** 3

function aBackup(changes: Partial<Backup> = {}): Backup {
  return {
    id: DAILY,
    label: '2026-12-26 03:00',
    origin: 'daily',
    bytes: 115_343_360,
    in_drive: true,
    expires_at: null,
    ...changes,
  }
}

const CONNECTED: Destination = {
  connected: true,
  kind: 's3',
  host: 's3.eu-central-003.backblazeb2.com',
  path: 'copias-del-taller',
  folder: 'open-garage-exportaciones',
  last_upload_at: '2026-12-26T02:04:00Z',
  last_failure_at: null,
  last_failure_reason: null,
  remote_backups: [DAILY, MANUAL],
}

function aStatus(changes: Partial<BackupStatus> = {}): BackupStatus {
  return {
    has_key: true,
    key_changed: false,
    free_bytes: 52 * GB,
    next_daily_at: '2026-12-27T02:00:00Z',
    last_backup: { id: DAILY, label: '2026-12-26 03:00', bytes: 115_343_360 },
    destination: CONNECTED,
    requests: [],
    last_failure: null,
    ...changes,
  }
}

function aRequest(kind: string, changes: Partial<BackupRequest> = {}): BackupRequest {
  return {
    id: `encargo-${kind}`,
    kind,
    status: 'pending',
    reason: null,
    backup_id: null,
    requested_at: '2026-12-27T09:12:00Z',
    finished_at: null,
    ...changes,
  }
}

afterEach(() => void vi.unstubAllGlobals())

function openPage(replies: Parameters<typeof fakeApi>[0] = {}) {
  const api = fakeApi({
    [CURRENT]: ok(anAdminSession()),
    [STATUS]: ok(aStatus()),
    [LIST]: aPage([aBackup()]),
    [EXPORTED]: failure(404, 'not_found', 'No hay ninguna exportación'),
    ...replies,
  })
  return { api, ...renderApp('/administracion/copias') }
}

const section = async () =>
  within((await screen.findByRole('heading', { name: 'Fuera del servidor' })).closest('section')!)
const read = (place: ReturnType<typeof within>, name: string) =>
  place.getByText(name).nextElementSibling?.textContent
const progress = () => screen.getAllByRole('status').find((one) => one.querySelector('ul') !== null)
/** «Traer al servidor» en la diaria y en la hecha a mano, las dos copias que hay allí. */
const fetchButtons = (place: ReturnType<typeof within>) =>
  place.getAllByRole('button', { name: 'Traer al servidor' }) as [HTMLElement, HTMLElement]
/** Lo que dice cada copia del destino, debajo de su fecha. */
const remoteNotes = (place: ReturnType<typeof within>) =>
  place
    .getAllByRole('listitem')
    .map((row: HTMLElement) => row.querySelectorAll('p')[1]?.textContent)

test('sin destino, dice que las copias solo están en este servidor', async () => {
  const destination = { ...CONNECTED, connected: false, kind: null, host: null, path: null }
  openPage({ [STATUS]: ok(aStatus({ destination: { ...destination, remote_backups: [] } })) })
  const place = await section()
  place.getByText(/^Sin destino, las copias solo están en este servidor/)
  expect(place.getAllByRole('button').map((one) => one.textContent)).toEqual([
    'Conectar un destino',
  ])
})

test('AC-009 y AC-014: con destino, dice dónde está y las copias que hay allí', async () => {
  openPage()
  const place = await section()
  expect(read(place, 'Tipo')).toBe('S3')
  expect(read(place, 'Servidor')).toBe('s3.eu-central-003.backblazeb2.com')
  expect(read(place, 'Bucket')).toBe('copias-del-taller')
  place.getByRole('heading', { name: 'Copias en el destino' })
  expect(remoteNotes(place)).toEqual(['Diaria', 'Hecha a mano'])
  expect(place.getAllByRole('button', { name: 'Traer al servidor' })).toHaveLength(2)
  // Y en la lista del servidor, la que también está allí.
  await screen.findByText('Diaria, 110 MB, también fuera')
})

test('AC-212: si el último intento falló, lo dice junto al destino', async () => {
  const failed = {
    last_failure_at: '2026-12-27T02:04:00Z',
    last_failure_reason: 'remote_unauthorized',
  }
  openPage({ [STATUS]: ok(aStatus({ destination: { ...CONNECTED, ...failed } })) })
  const place = await section()
  expect(read(place, 'Último intento')).toMatch(/hay que conectarlo otra vez\.$/)
})

test('AC-111: con la clave cambiada, dice por qué no se ven las copias de allí', async () => {
  const destination = { ...CONNECTED, remote_backups: [] }
  openPage({ [STATUS]: ok(aStatus({ key_changed: true, destination })) })
  const place = await section()
  place.getByText(/^Lo que hay allí se subió con otra clave de cifrado, y con esta no se abre/)
  expect(place.queryByRole('button', { name: 'Traer al servidor' })).toBeNull()
  expect(screen.getByText('Clave de cifrado').nextElementSibling?.textContent).toBe(
    'Ha cambiado: lo subido antes al destino no se abre con ella',
  )
})

test('sin copias allí todavía, lo dice', async () => {
  openPage({ [STATUS]: ok(aStatus({ destination: { ...CONNECTED, remote_backups: [] } })) })
  const place = await section()
  place.getByText('Ninguna todavía. Se sube sola cada copia nueva.')
})

function withFakeTimers() {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  onTestFinished(() => void vi.useRealTimers())
}

const nextCheck = () => act(() => vi.advanceTimersByTimeAsync(WATCH_MS))

test('AC-011 y AC-403: trae una copia, la ve avanzar y, al terminar, está en la lista', async () => {
  withFakeTimers()
  const asked = aRequest('fetch', { backup_id: DAILY })
  const { api, user } = openPage({ [FETCH]: ok(asked, 202) })
  const place = await section()
  const [daily, manual] = fetchButtons(place)
  await user.click(daily)
  await screen.findByText(/^Copia pedida al destino/)
  expect(api.sent.at(-1)).toEqual({ route: FETCH, body: undefined })
  expect(progress()?.textContent).toBe('Traer una copia del destino: esperando su turno')
  expect(daily).toHaveProperty('disabled', true)
  expect(manual).toHaveProperty('disabled', false)

  const fetched = aBackup({ id: '20261227T091300Z-drive', label: '2026-12-27 10:13' })
  const expires = { expires_at: '2026-12-29T09:13:00Z' }
  api.reply(STATUS, ok(aStatus()))
  api.reply(
    LIST,
    aPage([{ ...fetched, ...expires, origin: 'from_drive', in_drive: false }, aBackup()]),
  )
  await nextCheck()
  expect(progress()).toBeUndefined()
  await screen.findByText(/^Traída del destino, 110 MB\. Se borra el/)
  expect(daily).toHaveProperty('disabled', false)
})

test('una copia que ya no está allí lo dice, y se puede pedir otra', async () => {
  const gone = failure(404, 'not_found', 'Esa copia no está en el destino')
  const { user } = openPage({ [FETCH]: gone })
  const place = await section()
  const [daily, manual] = fetchButtons(place)
  await user.click(daily)
  await place.findByText('Esa copia no está en el destino')
  expect(manual).toHaveProperty('disabled', false)
})

test('«Subir ahora» lo pide, y no deja pedir otra mientras tanto', async () => {
  const { api, user } = openPage({ [UPLOAD]: ok(aRequest('upload'), 202) })
  const place = await section()
  await user.click(place.getByRole('button', { name: 'Subir ahora' }))
  await screen.findByText('Subida pedida. Al terminar, «Última subida» dirá la hora.')
  expect(api.sent.at(-1)).toEqual({ route: UPLOAD, body: undefined })
  expect(progress()?.textContent).toBe('Subir al destino: esperando su turno')
  expect(place.getByRole('button', { name: 'Subir ahora' })).toHaveProperty('disabled', true)
})

test('con una subida ya pedida, «Subir ahora» no se puede pulsar', async () => {
  openPage({ [STATUS]: ok(aStatus({ requests: [aRequest('upload', { status: 'running' })] })) })
  const place = await section()
  expect(place.getByRole('button', { name: 'Subir ahora' })).toHaveProperty('disabled', true)
})

test('si no se puede subir, dice por qué', async () => {
  const noKey = failure(409, 'conflict', 'Falta la clave de cifrado en el servidor')
  const { user } = openPage({ [UPLOAD]: noKey })
  const place = await section()
  await user.click(place.getByRole('button', { name: 'Subir ahora' }))
  await place.findByText('Falta la clave de cifrado en el servidor')
})

test('AC-012: desconectar pregunta antes, y se puede dejar como está', async () => {
  const { api, user } = openPage()
  const place = await section()
  const disconnect = place.getByRole('button', { name: 'Desconectar' })
  await user.click(disconnect)
  const dialog = within(screen.getByRole('dialog', { name: '¿Desconectar el destino?' }))
  dialog.getByText(/^Lo que hay allí no se borra/)
  await user.click(dialog.getByRole('button', { name: 'Dejarlo conectado' }))
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(api.sent.map(({ route }) => route)).not.toContain(DISCONNECT)
  expect(read(place, 'Tipo')).toBe('S3')
})

test('AC-012: al desconectar, deja de verse el destino y lo que había allí', async () => {
  const { api, user } = openPage({ [DISCONNECT]: noContent() })
  const place = await section()
  await screen.findByText('Diaria, 110 MB, también fuera')
  await user.click(place.getByRole('button', { name: 'Desconectar' }))
  const dialog = within(screen.getByRole('dialog'))
  await user.click(dialog.getByRole('button', { name: 'Desconectar' }))
  await screen.findByText('Destino desconectado. Lo que había allí sigue allí.')
  expect(api.sent.at(-1)).toEqual({ route: DISCONNECT, body: undefined })
  expect(screen.queryByRole('dialog')).toBeNull()
  place.getByText(/^Sin destino, las copias solo están en este servidor/)
  expect(place.queryByRole('heading', { name: 'Copias en el destino' })).toBeNull()
  expect(screen.getByText('Destino').nextElementSibling?.textContent).toBe('Sin conectar')
  screen.getByText('Diaria, 110 MB')
})

test('si no se puede desconectar, lo dice en la ventana y el destino sigue', async () => {
  const unusable = failure(503, 'service_unavailable', 'No se puede usar la carpeta de las copias')
  const { user } = openPage({ [DISCONNECT]: unusable })
  const place = await section()
  await user.click(place.getByRole('button', { name: 'Desconectar' }))
  const dialog = within(screen.getByRole('dialog'))
  await user.click(dialog.getByRole('button', { name: 'Desconectar' }))
  await dialog.findByText(/^No se puede usar la carpeta de las copias/)
  expect(read(place, 'Tipo')).toBe('S3')
})
