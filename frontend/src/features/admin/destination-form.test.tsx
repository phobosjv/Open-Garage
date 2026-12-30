import { act, screen, within } from '@testing-library/react'
import { afterEach, expect, onTestFinished, test, vi } from 'vitest'

import type { BackupRequest, BackupStatus } from '../../lib/backups'
import type { Destination } from '../../lib/destinations'
import { aPage, anAdminSession, failure, fakeApi, ok } from '../../test/fake-api'
import { renderApp } from '../../test/render-app'
import { WATCH_MS } from './BackupsPage'

// Conectar y cambiar el destino (AC-407). Lo demás del destino, en destination.test.tsx.

const CURRENT = 'GET /sessions/current'
const STATUS = 'GET /backup-status'
const LIST = 'GET /backups?limit=20&offset=0'
const EXPORTED = 'GET /backup-exports/current'
const CONNECT = 'PUT /backup-destination'
const GB = 1024 ** 3

const NONE: Destination = {
  connected: false,
  kind: null,
  host: null,
  path: null,
  folder: 'open-garage-exportaciones',
  last_upload_at: null,
  last_failure_at: null,
  last_failure_reason: null,
  remote_backups: [],
}

const S3: Destination = {
  ...NONE,
  connected: true,
  kind: 's3',
  host: 's3.eu-central-003.backblazeb2.com',
  path: 'copias-del-taller',
}

function aStatus(changes: Partial<BackupStatus> = {}): BackupStatus {
  return {
    has_key: true,
    key_changed: false,
    free_bytes: 52 * GB,
    next_daily_at: '2026-12-27T02:00:00Z',
    last_backup: null,
    destination: NONE,
    requests: [],
    last_failure: null,
    ...changes,
  }
}

const TESTING: BackupRequest = {
  id: 'encargo-connect',
  kind: 'connect',
  status: 'pending',
  reason: null,
  backup_id: null,
  requested_at: '2026-12-27T09:12:00Z',
  finished_at: null,
}

afterEach(() => void vi.unstubAllGlobals())

function openPage(replies: Parameters<typeof fakeApi>[0] = {}) {
  const api = fakeApi({
    [CURRENT]: ok(anAdminSession()),
    [STATUS]: ok(aStatus()),
    [LIST]: aPage([]),
    [EXPORTED]: failure(404, 'not_found', 'No hay ninguna exportación'),
    ...replies,
  })
  return { api, ...renderApp('/administracion/copias') }
}

const section = async () =>
  within((await screen.findByRole('heading', { name: 'Fuera del servidor' })).closest('section')!)

/** Abre el formulario con ese botón y lo devuelve. */
async function openForm(user: ReturnType<typeof renderApp>['user'], button: string, title: string) {
  await user.click((await section()).getByRole('button', { name: button }))
  return within(screen.getByRole('dialog', { name: title }))
}

const S3_TYPED = {
  'Dirección del servicio': ' https://s3.eu-central-003.backblazeb2.com ',
  Bucket: 'copias-del-taller',
  'Identificador de la clave': '003a1b2c3d4e5f6000000001',
  'Clave secreta': 'K003unSecretoInventado',
}

const HOST_KEY = '[u123456.your-storagebox.de]:23 ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIEjemplo'

test('AC-407: sin destino, se conecta uno S3 y se ve probarse', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  onTestFinished(() => void vi.useRealTimers())
  const { api, user } = openPage({ [CONNECT]: ok(TESTING, 202) })
  const form = await openForm(user, 'Conectar un destino', 'Conectar un destino')
  expect(form.getByRole('radio', { name: 'S3' })).toHaveProperty('checked', true)
  for (const [label, value] of Object.entries(S3_TYPED)) {
    await user.type(form.getByLabelText(label), value)
  }
  await user.click(form.getByRole('button', { name: 'Guardar y probar' }))
  await screen.findByText(/^Datos guardados\. Se están probando/)
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(api.sent.at(-1)).toEqual({
    route: CONNECT,
    body: {
      kind: 's3',
      endpoint: 'https://s3.eu-central-003.backblazeb2.com',
      region: '',
      bucket: 'copias-del-taller',
      access_key_id: '003a1b2c3d4e5f6000000001',
      secret_access_key: 'K003unSecretoInventado',
    },
  })
  const place = await section()
  expect(place.getByRole('button', { name: 'Conectar un destino' })).toHaveProperty(
    'disabled',
    true,
  )

  api.reply(STATUS, ok(aStatus({ destination: S3 })))
  await act(() => vi.advanceTimersByTimeAsync(WATCH_MS))
  expect(place.getByText('Bucket').nextElementSibling?.textContent).toBe('copias-del-taller')
})

test('AC-407: uno SFTP lleva solo lo suyo, y la contraseña tal cual', async () => {
  const { api, user } = openPage({ [CONNECT]: ok(TESTING, 202) })
  const form = await openForm(user, 'Conectar un destino', 'Conectar un destino')
  await user.click(form.getByRole('radio', { name: 'SFTP' }))
  await user.type(form.getByLabelText('Servidor'), 'u123456.your-storagebox.de')
  await user.type(form.getByLabelText('Puerto'), '23')
  await user.type(form.getByLabelText('Usuario'), 'u123456')
  await user.type(form.getByLabelText('Contraseña'), ' una frase inventada ')
  await user.type(form.getByLabelText('Carpeta'), 'taller')
  await user.click(form.getByLabelText('Huella del servidor'))
  await user.paste(`# u123456.your-storagebox.de:23 SSH-2.0-OpenSSH\n${HOST_KEY}\n`)
  await user.click(form.getByRole('button', { name: 'Guardar y probar' }))
  await screen.findByText(/^Datos guardados/)
  expect(api.sent.at(-1)?.body).toEqual({
    kind: 'sftp',
    host: 'u123456.your-storagebox.de',
    port: 23,
    user: 'u123456',
    password: ' una frase inventada ',
    folder: 'taller',
    host_key: `# u123456.your-storagebox.de:23 SSH-2.0-OpenSSH\n${HOST_KEY}`,
  })
})

test('un puerto que no va en cifras se dice junto a él, sin enviar nada', async () => {
  const { api, user } = openPage()
  const form = await openForm(user, 'Conectar un destino', 'Conectar un destino')
  await user.click(form.getByRole('radio', { name: 'SFTP' }))
  await user.type(form.getByLabelText('Servidor'), 'nas.casa.example')
  const port = form.getByLabelText('Puerto')
  await user.type(port, 'veintidós')
  await user.type(form.getByLabelText('Usuario'), 'taller')
  await user.type(form.getByLabelText('Contraseña'), 'una frase inventada')
  await user.click(form.getByLabelText('Huella del servidor'))
  await user.paste(HOST_KEY)
  await user.click(form.getByRole('button', { name: 'Guardar y probar' }))
  await form.findByText('Escribe el puerto en cifras, o déjalo vacío')
  expect(port.getAttribute('aria-invalid')).toBe('true')
  expect(api.sent.map(({ route }) => route)).not.toContain(CONNECT)
})

test('AC-211: un dato que no vale se dice junto a su campo, y lo escrito sigue ahí', async () => {
  const message = 'Escribe https:// y el nombre del servidor, sin ruta ni usuario'
  const wrong = failure(422, 'validation_error', message, { fields: ['body.endpoint'] })
  const { user } = openPage({ [CONNECT]: wrong })
  const form = await openForm(user, 'Conectar un destino', 'Conectar un destino')
  for (const [label, value] of Object.entries(S3_TYPED)) {
    await user.type(form.getByLabelText(label), value)
  }
  await user.click(form.getByRole('button', { name: 'Guardar y probar' }))
  const endpoint = form.getByLabelText('Dirección del servicio')
  await form.findByText(message)
  expect(endpoint.getAttribute('aria-invalid')).toBe('true')
  expect(document.activeElement).toBe(endpoint)
  expect(form.getByLabelText<HTMLInputElement>('Bucket').value).toBe('copias-del-taller')
})

test('si no se puede probar ahora, lo dice en la ventana', async () => {
  const busy = failure(409, 'conflict', 'Ya se está probando un destino. Espera a que termine')
  const { user } = openPage({ [CONNECT]: busy })
  const form = await openForm(user, 'Conectar un destino', 'Conectar un destino')
  for (const [label, value] of Object.entries(S3_TYPED)) {
    await user.type(form.getByLabelText(label), value)
  }
  await user.click(form.getByRole('button', { name: 'Guardar y probar' }))
  await form.findByText('Ya se está probando un destino. Espera a que termine')
})

test('AC-407: el navegador no rellena ni la clave ni la contraseña, ni al cambiarlo', async () => {
  const { user } = openPage({ [STATUS]: ok(aStatus({ destination: S3 })) })
  let form = await openForm(user, 'Cambiar', 'Cambiar el destino')
  form.getByText(/sustituye al de ahora/)
  const secret = form.getByLabelText<HTMLInputElement>('Clave secreta')
  expect([secret.type, secret.autocomplete]).toEqual(['password', 'new-password'])
  expect(form.getByLabelText<HTMLInputElement>('Bucket').autocomplete).toBe('off')
  await user.type(secret, 'K003unSecretoInventado')
  await user.click(form.getByRole('button', { name: 'Cancelar' }))
  expect(screen.queryByRole('dialog')).toBeNull()

  form = await openForm(user, 'Cambiar', 'Cambiar el destino')
  expect(form.getByLabelText<HTMLInputElement>('Clave secreta').value).toBe('')
  await user.click(form.getByRole('radio', { name: 'SFTP' }))
  const password = form.getByLabelText<HTMLInputElement>('Contraseña')
  expect([password.type, password.autocomplete]).toEqual(['password', 'new-password'])
})

test('el formulario enlaza al manual de administración', async () => {
  const { user } = openPage()
  const form = await openForm(user, 'Conectar un destino', 'Conectar un destino')
  const manual = form.getByRole('link', { name: 'manual de administración' })
  expect(manual.getAttribute('href')).toBe('/manual-de-administracion.pdf')
})

test('mientras se prueba uno, no se puede enviar otro', async () => {
  openPage({ [STATUS]: ok(aStatus({ destination: S3, requests: [TESTING] })) })
  const place = await section()
  expect(place.getByRole('button', { name: 'Cambiar' })).toHaveProperty('disabled', true)
  screen.getByText('Probar el destino: esperando su turno')
})

test('AC-407: si no vale, arriba sale el motivo y sigue sin destino', async () => {
  const at = '2026-12-27T09:13:00Z'
  const last_failure = { kind: 'connect', reason: 'remote_unauthorized', at }
  openPage({ [STATUS]: ok(aStatus({ last_failure })) })
  await screen.findByText(/falló al probar el destino\. El destino no acepta los datos de acceso/)
  const place = await section()
  expect(place.getByRole('button', { name: 'Conectar un destino' })).toHaveProperty(
    'disabled',
    false,
  )
})
