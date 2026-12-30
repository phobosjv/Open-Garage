import { afterEach, expect, test, vi } from 'vitest'

import { fakeApi, ok } from '../test/fake-api'
import {
  backupsApi,
  backupText,
  destinationText,
  importProblem,
  kindText,
  originText,
  reasonText,
  requestText,
  spaceText,
  type BackupStatus,
} from './backups'
import { dayAndTimeOf } from './dates'

afterEach(() => void vi.unstubAllGlobals())

const REASONS = [
  'unexpected_error',
  'interrupted',
  'storage_full',
  'target_unavailable',
  'no_key',
  'not_connected',
  'remote_unauthorized',
  'remote_full',
  'remote_unreachable',
  'wrong_key',
  'not_an_export',
  'damaged',
  'newer_version',
  'migration_failed',
]

test('cada motivo de la lista del contrato tiene su texto, y uno nuevo también', () => {
  const unknown = reasonText('motivo_nuevo')
  expect(unknown).toBe('Ha fallado por un motivo que esta web no conoce: motivo_nuevo.')
  const texts = REASONS.map(reasonText)
  expect(texts.filter((text) => text.startsWith('Ha fallado por un motivo'))).toEqual([])
  expect(new Set(texts).size).toBe(REASONS.length)
})

test('cada encargo y cada origen tienen su nombre, y uno nuevo también', () => {
  const kinds = ['backup', 'upload', 'export', 'fetch', 'restore', 'connect', 'import']
  expect(new Set(kinds.map(kindText)).size).toBe(kinds.length)
  expect(kindText('otro')).toBe('hacer un encargo')
  const origins = ['daily', 'manual', 'before_restore', 'imported', 'from_drive']
  expect(origins.map(originText)).not.toContain('De otro tipo')
  expect(originText('otro')).toBe('De otro tipo')
})

test('un encargo dice qué hace y si ya ha empezado', () => {
  const request = { kind: 'upload', status: 'pending' }
  expect(requestText({ ...aRequest(), ...request })).toBe('Subir al destino: esperando su turno')
  expect(requestText({ ...aRequest(), ...request, status: 'running' })).toBe(
    'Subir al destino: en marcha',
  )
})

test('el espacio se dice en gigas a partir de uno, y en megas antes', () => {
  expect(spaceText(1024 ** 3)).toBe('1 GB')
  expect(spaceText(51.25 * 1024 ** 3)).toBe('51,3 GB')
  expect(spaceText(500 * 1024 ** 2)).toBe('500 MB')
  expect(spaceText(300 * 1024)).toBe('300 KB')
})

test('una copia sin tamaño conocido se dice solo con su fecha', () => {
  expect(backupText({ id: 'x', label: '2026-12-26 03:00', bytes: 110 * 1024 ** 2 })).toBe(
    '2026-12-26 03:00, 110 MB',
  )
  expect(backupText({ id: 'x', label: '2026-12-26 03:00', bytes: null })).toBe('2026-12-26 03:00')
})

test('el destino dice si está conectado y cuándo se subió por última vez', () => {
  const destination = {
    connected: false,
    folder: 'open-garage-exportaciones',
    last_upload_at: null,
    last_failure_at: null,
    last_failure_reason: null,
    remote_backups: [],
  }
  expect(destinationText(destination)).toBe('Sin conectar')
  expect(destinationText({ ...destination, connected: true })).toBe(
    'Conectado, sin nada subido todavía',
  )
  const at = '2026-12-26T02:04:00Z'
  expect(destinationText({ ...destination, connected: true, last_upload_at: at })).toBe(
    `Conectado. Última subida: ${dayAndTimeOf(at)}`,
  )
})

test('un identificador de copia no puede llevar la petición a otro sitio', async () => {
  const api = fakeApi({ 'POST /backups/..%2Fsessions%3Fx/restorations': ok(aRequest(), 202) })
  await backupsApi.restore('../sessions?x', { password: 'una frase', confirmation: 'x' })
  expect(api.sent).toHaveLength(1)
})

test('exportar tampoco puede llevar la petición a otro sitio', async () => {
  const api = fakeApi({ 'POST /backups/..%2Fsessions%3Fx/exports': ok(aRequest(), 202) })
  await backupsApi.export('../sessions?x')
  expect(api.sent).toHaveLength(1)
})

const GB = 1024 ** 3
/** Como empieza todo lo que cifra rclone. */
const ENCRYPTED = 'RCLONE\0\0'

/** Un fichero exportado. `size` es lo que dice que mide, si no es verdad. */
function anExport(content = `${ENCRYPTED}y lo demás`, size?: number) {
  const file = new File([content], 'open-garage-2026-12-26-0300.tar.bin')
  if (size !== undefined) Object.defineProperty(file, 'size', { value: size })
  return file
}

function aStatus(changes: Partial<BackupStatus> = {}): BackupStatus {
  const destination = { connected: false, folder: 'x', last_upload_at: null }
  return {
    has_key: true,
    key_changed: false,
    free_bytes: 52 * GB,
    next_daily_at: '2026-12-27T02:00:00Z',
    last_backup: null,
    destination: {
      ...destination,
      last_failure_at: null,
      last_failure_reason: null,
      remote_backups: [],
    },
    requests: [],
    last_failure: null,
    ...changes,
  }
}

test('se puede importar lo que empieza como un fichero de rclone, si hay clave y cabe', async () => {
  expect(await importProblem(anExport(), aStatus())).toBeNull()
  // Siempre quedan 2 GB libres (OPS-R004): justo eso, vale.
  expect(await importProblem(anExport(undefined, GB), aStatus({ free_bytes: 3 * GB }))).toBeNull()
})

test.each([
  ['sin clave', anExport(), { has_key: false }, 'Falta la clave de cifrado en el servidor'],
  [
    'con otra esperando',
    anExport(),
    { requests: [aRequest('import')] },
    'Ya hay una copia esperando',
  ],
  ['de más de 64 GB', anExport(undefined, 64 * GB + 1), { free_bytes: 200 * GB }, 'Pasa de 64 GB'],
  ['sin su margen', anExport(undefined, GB + 1), { free_bytes: 3 * GB }, 'No cabe: en el disco'],
  ['sin los dos ceros', anExport('RCLONE y lo demás'), {}, 'No es una copia exportada'],
  ['más corto', anExport('RCLONE'), {}, 'No es una copia exportada'],
  ['un PDF', anExport('%PDF-1.7'), {}, 'No es una copia exportada'],
])('no se importa %s, y se dice antes de enviarlo', async (_, file, changes, text) => {
  expect(await importProblem(file, aStatus(changes))).toMatch(new RegExp(`^${text}`))
})

function aRequest(kind = 'backup') {
  return {
    id: 'encargo-1',
    kind,
    status: 'pending',
    reason: null,
    backup_id: null,
    requested_at: '2026-12-26T09:12:00Z',
    finished_at: null,
  }
}

test('los motivos del destino también tienen su texto, y ningún texto habla ya de Drive', () => {
  const reasons = [...REASONS, 'remote_not_found', 'remote_host_changed']
  const texts = reasons.map(reasonText)
  expect(texts.filter((text) => text.startsWith('Ha fallado por un motivo'))).toEqual([])
  expect(new Set(texts).size).toBe(reasons.length)
  const kinds = ['upload', 'fetch', 'connect'].map(kindText)
  expect(kinds).toEqual(['subir al destino', 'traer una copia del destino', 'probar el destino'])
  expect(originText('from_drive')).toBe('Traída del destino')
  expect([...texts, ...kinds].filter((text) => /Drive|Google/.test(text))).toEqual([])
})
