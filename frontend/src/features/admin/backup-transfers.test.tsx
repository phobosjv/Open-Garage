import { act, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, onTestFinished, test, vi } from 'vitest'

import type { Backup, BackupRequest, BackupStatus, CurrentExport } from '../../lib/backups'
import { dayAndTimeOf } from '../../lib/dates'
import { aPage, anAdminSession, failure, fakeApi, ok } from '../../test/fake-api'
import { renderApp } from '../../test/render-app'
import { WATCH_MS } from './BackupsPage'

// Exportar, descargar e importar. Lo demás de la pantalla está en backups.test.tsx.

const CURRENT = 'GET /sessions/current'
const STATUS = 'GET /backup-status'
const LIST = 'GET /backups?limit=20&offset=0'
const EXPORT = 'POST /backups/20261226T020000Z-diaria/exports'
const EXPORTED = 'GET /backup-exports/current'
const IMPORT = 'POST /backup-imports'
const GB = 1024 ** 3

const BACKUP: Backup = {
  id: '20261226T020000Z-diaria',
  label: '2026-12-26 03:00',
  origin: 'daily',
  bytes: 115_343_360,
  in_drive: false,
  expires_at: null,
}

const AN_EXPORT: CurrentExport = {
  backup_id: BACKUP.id,
  label: BACKUP.label,
  file_name: 'open-garage-2026-12-26-0300.tar.bin',
  bytes: 115_343_360,
  expires_at: '2026-12-27T10:05:00Z',
}

function aStatus(changes: Partial<BackupStatus> = {}): BackupStatus {
  return {
    has_key: true,
    key_changed: false,
    free_bytes: 52 * GB,
    next_daily_at: '2026-12-27T02:00:00Z',
    last_backup: { id: BACKUP.id, label: BACKUP.label, bytes: BACKUP.bytes },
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

function aRequest(kind: string): BackupRequest {
  return {
    id: `encargo-${kind}`,
    kind,
    status: 'pending',
    reason: null,
    backup_id: null,
    requested_at: '2026-12-26T09:12:00Z',
    finished_at: null,
  }
}

/** Un fichero exportado: empieza como todo lo que cifra rclone. */
const anExportedFile = (start = 'RCLONE\0\0') =>
  new File([`${start}y lo demás`], 'open-garage-2026-12-26-0300.tar.bin')

const button = (name: string) => screen.getByRole('button', { name })
const chooser = () => screen.findByLabelText<HTMLInputElement>('Elegir el fichero')
const progress = () => screen.getAllByRole('status').find((one) => one.querySelector('ul') !== null)

afterEach(() => void vi.unstubAllGlobals())

function openPage(replies: Parameters<typeof fakeApi>[0] = {}) {
  const api = fakeApi({
    [CURRENT]: ok(anAdminSession()),
    [STATUS]: ok(aStatus()),
    [LIST]: aPage([BACKUP]),
    [EXPORTED]: failure(404, 'not_found', 'No hay ninguna exportación. Exporta una copia'),
    ...replies,
  })
  return { api, ...renderApp('/administracion/copias') }
}

function slowReply() {
  let answer: (response: Response) => void = () => undefined
  const reply = () => new Promise<Response>((resolve) => (answer = resolve))
  return { reply, answer: (response: Response) => answer(response) }
}

test('AC-405: exporta una copia de la lista, la ve avanzar y, al terminar, la descarga', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  onTestFinished(() => void vi.useRealTimers())
  const { api, user } = openPage({ [EXPORT]: ok(aRequest('export'), 202) })
  await screen.findByText('Ninguna todavía. Pulsa «Exportar» en una copia de la lista.')
  await user.click(button('Exportar'))
  await screen.findByText('Exportación pedida. Al terminar, se descarga desde «Exportación».')
  expect(progress()?.textContent).toBe('Exportar una copia: esperando su turno')
  expect(button('Exportar')).toHaveProperty('disabled', true)

  api.reply(EXPORTED, ok(AN_EXPORT))
  await act(() => vi.advanceTimersByTimeAsync(WATCH_MS))
  const download = await screen.findByRole('link', { name: 'Descargar' })
  expect(download.getAttribute('href')).toBe('/api/v1/backup-exports/current/file')
  expect(download.hasAttribute('download')).toBe(true)
  const note = `Cifrada, 110 MB. Se puede descargar hasta el ${dayAndTimeOf(AN_EXPORT.expires_at)}`
  expect(screen.getByText(note).previousElementSibling?.textContent).toBe('2026-12-26 03:00')
  expect(button('Exportar')).toHaveProperty('disabled', false)
})

test('AC-405: sin clave, exportar dice por qué', async () => {
  const message = 'Falta la clave de cifrado en el servidor'
  const { user } = openPage({ [EXPORT]: failure(409, 'conflict', message) })
  await user.click(await screen.findByRole('button', { name: 'Exportar' }))
  expect((await screen.findByRole('alert')).textContent).toBe(message)
})

test('AC-406: importa un fichero exportado, viendo cuánto lleva subido', async () => {
  const slow = slowReply()
  const { api, user } = openPage({ [IMPORT]: slow.reply })
  await user.upload(await chooser(), anExportedFile())
  await waitFor(() => expect(api.lastUpload()).toBeTruthy())
  api.lastUpload()?.progress(0.5)
  expect(await screen.findByText(/^Subiendo: 50 %/)).toBeTruthy()
  expect(button('Cancelar')).toBeTruthy()
  // Con todo enviado, cancelar ya no serviría.
  api.lastUpload()?.progress(1)
  expect(await screen.findByText('Enviado. Guardándolo en el servidor…')).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Cancelar' })).toBeNull()

  slow.answer(ok(aRequest('import'), 202))
  const done = await screen.findByText(/^Copia subida. Si pasa la comprobación/)
  expect(document.activeElement).toBe(done.parentElement)
  expect(progress()?.textContent).toBe('Importar una copia: esperando su turno')
  const form = api.sent.find(({ route }) => route === IMPORT)?.body as FormData
  const sent = [...form.entries()].map(([name, value]) => [name, (value as File).name])
  expect(sent).toEqual([['file', 'open-garage-2026-12-26-0300.tar.bin']])
})

test.each([
  ['no es un fichero de rclone', {}, anExportedFile('%PDF-1.7'), 'No es una copia exportada'],
  ['falta la clave', { has_key: false }, anExportedFile(), 'Falta la clave de cifrado'],
])('AC-406: si %s, lo dice sin enviarlo', async (_, changes, file, text) => {
  const { api, user } = openPage({ [STATUS]: ok(aStatus(changes)) })
  await user.upload(await chooser(), file)
  expect((await screen.findByRole('alert')).textContent).toMatch(new RegExp(`^${text}`))
  expect(api.lastUpload()).toBeUndefined()
})

test('AC-406: al cancelar vuelve a dejar elegirlo, sin avisar de nada', async () => {
  const { api, user } = openPage({ [IMPORT]: slowReply().reply })
  await user.upload(await chooser(), anExportedFile())
  await waitFor(() => expect(api.lastUpload()).toBeTruthy())
  await user.click(button('Cancelar'))
  await waitFor(async () => expect(document.activeElement).toBe(await chooser()))
  expect(api.lastUpload()?.isAborted).toBe(true)
  expect(screen.queryByRole('alert')).toBeNull()
  expect(screen.queryByText(/^Copia subida/)).toBeNull()
})

test('AC-406: lo que rechaza el servidor se dice', async () => {
  const message = 'Ese fichero no es una copia exportada de Open Garage'
  const details = { fields: ['body.file'] }
  const { user } = openPage({ [IMPORT]: failure(422, 'validation_error', message, details) })
  await user.upload(await chooser(), anExportedFile())
  expect((await screen.findByRole('alert')).textContent).toBe(message)
  expect(screen.queryByText(/^Copia subida/)).toBeNull()
  await waitFor(async () => expect(document.activeElement).toBe(await chooser()))
})
