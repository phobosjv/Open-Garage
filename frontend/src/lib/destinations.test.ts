import { afterEach, expect, test, vi } from 'vitest'

import { fakeApi, ok } from '../test/fake-api'
import { dayAndTimeOf } from './dates'
import {
  destinationFacts,
  destinationsApi,
  remoteBackupText,
  type Destination,
} from './destinations'

afterEach(() => void vi.unstubAllGlobals())

function aDestination(changes: Partial<Destination> = {}): Destination {
  return {
    connected: true,
    kind: 's3',
    host: 's3.eu-central-003.backblazeb2.com',
    path: 'copias-del-taller',
    folder: 'open-garage-exportaciones',
    last_upload_at: null,
    last_failure_at: null,
    last_failure_reason: null,
    remote_backups: [],
    ...changes,
  }
}

test('una copia del destino se lee como las del servidor, en la hora del dispositivo', () => {
  const { title, note } = remoteBackupText('20261226T020000Z-diaria')
  expect(title).toMatch(/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/)
  // Sin zona, la fecha se lee en la del dispositivo: tiene que ser el mismo momento.
  expect(new Date(title.replace(' ', 'T')).getTime()).toBe(Date.parse('2026-12-26T02:00:00Z'))
  expect(note).toBe('Diaria')
})

test.each([
  ['20261226T101500Z-manual', 'Hecha a mano'],
  ['20261224T080000Z-previa', 'Previa a restaurar'],
  ['20261223T090000Z-importada', 'Importada'],
  ['20261222T090000Z-drive', 'Traída del destino'],
  ['20261221T090000Z-otra', 'De otro tipo'],
])('el final del nombre dice de dónde viene: %s', (id, note) => {
  expect(remoteBackupText(id).note).toBe(note)
})

test.each([
  'una-copia',
  '2026-12-26-diaria',
  '20261226T020000Z-diaria/../x',
  '20261326T020000Z-diaria',
])('un nombre que no entiende sale tal cual: %s', (id) => {
  expect(remoteBackupText(id)).toEqual({ title: id, note: 'De otro tipo' })
})

test('de uno S3 dice el tipo, el servidor, el bucket y la última subida', () => {
  const at = '2026-12-26T02:04:00Z'
  expect(destinationFacts(aDestination())).toEqual([
    ['Tipo', 'S3'],
    ['Servidor', 's3.eu-central-003.backblazeb2.com'],
    ['Bucket', 'copias-del-taller'],
    ['Última subida', 'Todavía ninguna'],
  ])
  expect(destinationFacts(aDestination({ last_upload_at: at }))[3]).toEqual([
    'Última subida',
    dayAndTimeOf(at),
  ])
})

test('de uno SFTP dice su carpeta, también si es la de inicio', () => {
  const sftp = aDestination({ kind: 'sftp', host: 'u123456.your-storagebox.de', path: 'taller' })
  expect(destinationFacts(sftp).slice(0, 3)).toEqual([
    ['Tipo', 'SFTP'],
    ['Servidor', 'u123456.your-storagebox.de'],
    ['Carpeta', 'taller'],
  ])
  expect(destinationFacts({ ...sftp, path: '' })[2]).toEqual([
    'Carpeta',
    'La de inicio del usuario',
  ])
})

test('un tipo que esta web no conoce sale como lo dice la API', () => {
  expect(destinationFacts(aDestination({ kind: 'webdav', path: 'x' }))[0]).toEqual([
    'Tipo',
    'webdav',
  ])
})

test('AC-212: si el último intento falló después de la última subida, dice cuándo y por qué', () => {
  const failed = { last_failure_at: '2026-12-27T02:04:00Z', last_failure_reason: 'remote_full' }
  const facts = destinationFacts(
    aDestination({ ...failed, last_upload_at: '2026-12-26T02:04:00Z' }),
  )
  expect(facts.at(-1)).toEqual([
    'Último intento',
    `Falló el ${dayAndTimeOf(failed.last_failure_at)}. El destino está lleno.`,
  ])
  const unauthorized = { ...failed, last_failure_reason: 'remote_unauthorized' }
  expect(destinationFacts(aDestination(unauthorized)).at(-1)?.[1]).toMatch(
    /hay que conectarlo otra vez\.$/,
  )
})

test('un fallo anterior a la última subida buena ya no se dice', () => {
  const old = {
    last_failure_at: '2026-12-25T02:04:00Z',
    last_failure_reason: 'remote_unreachable',
    last_upload_at: '2026-12-26T02:04:00Z',
  }
  expect(destinationFacts(aDestination(old)).map(([name]) => name)).not.toContain('Último intento')
})

test('el nombre de una copia no puede llevar la petición a otro sitio', async () => {
  const request = {
    id: 'encargo-1',
    kind: 'fetch',
    status: 'pending',
    reason: null,
    backup_id: '../backups?x',
    requested_at: '2026-12-26T09:12:00Z',
    finished_at: null,
  }
  const api = fakeApi({ 'POST /remote-backups/..%2Fbackups%3Fx/fetches': ok(request, 202) })
  await destinationsApi.fetch('../backups?x')
  expect(api.sent).toHaveLength(1)
})
