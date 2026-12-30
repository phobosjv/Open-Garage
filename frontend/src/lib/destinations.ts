import { fieldError, request } from './api'
import type { DestinationRequest, DestinationResponse } from './api-types'
import { originText, reasonText, type BackupRequest } from './backups'
import { dayAndTimeOf } from './dates'

export type Destination = DestinationResponse

/** El destino de las copias, fuera del servidor (ADR-0025). Solo contesta a quien la administra. */
export const destinationsApi = {
  /** Lo deja probándose: si va, sustituye al que hubiera (OPS-R015). */
  connect: (body: DestinationRequest) =>
    request<BackupRequest>('PUT', '/backup-destination', { body }),
  upload: () => request<BackupRequest>('POST', '/backup-uploads'),
  disconnect: () => request<void>('DELETE', '/backup-destination'),
  /** `id`, el nombre que la copia tiene allí. */
  fetch: (id: string) =>
    request<BackupRequest>('POST', `/remote-backups/${encodeURIComponent(id)}/fetches`),
}

export type DestinationKind = 's3' | 'sftp'

/** Lo escrito en el formulario, de los dos tipos: cambiar de tipo no borra lo del otro. */
export interface DestinationDraft {
  kind: DestinationKind
  endpoint: string
  region: string
  bucket: string
  access_key_id: string
  secret_access_key: string
  host: string
  port: string
  user: string
  password: string
  folder: string
  host_key: string
}

export const EMPTY_DRAFT: DestinationDraft = {
  kind: 's3',
  endpoint: '',
  region: '',
  bucket: '',
  access_key_id: '',
  secret_access_key: '',
  host: '',
  port: '',
  user: '',
  password: '',
  folder: '',
  host_key: '',
}

/**
 * Solo los datos del tipo elegido, sin los espacios de los extremos, que se cuelan al pegar. La
 * contraseña va tal cual: puede llevarlos. Un puerto que no va en cifras se dice antes de enviarlo.
 */
export function destinationRequest(draft: DestinationDraft): DestinationRequest {
  const clean = (name: Exclude<keyof DestinationDraft, 'kind'>) => draft[name].trim()
  if (draft.kind === 's3') {
    const [endpoint, region, bucket] = [clean('endpoint'), clean('region'), clean('bucket')]
    const [access_key_id, secret_access_key] = [clean('access_key_id'), clean('secret_access_key')]
    return { kind: 's3', endpoint, region, bucket, access_key_id, secret_access_key }
  }
  const port = clean('port')
  if (!/^\d{0,5}$/.test(port))
    throw fieldError('port', 'Escribe el puerto en cifras, o déjalo vacío')
  return {
    kind: 'sftp',
    host: clean('host'),
    port: port === '' ? null : Number(port),
    user: clean('user'),
    password: draft.password,
    folder: clean('folder'),
    host_key: clean('host_key'),
  }
}

/** Como quedan el destino y sus copias al desconectarlo: el estado deja de decir nada de él. */
export const DISCONNECTED: Omit<Destination, 'folder'> = {
  connected: false,
  kind: null,
  host: null,
  path: null,
  last_upload_at: null,
  last_failure_at: null,
  last_failure_reason: null,
  remote_backups: [],
}

/** Cómo acaba el nombre de una copia, según de dónde viene (ops_contracts.md). */
const ORIGINS_BY_SUFFIX: Partial<Record<string, string>> = {
  diaria: 'daily',
  manual: 'manual',
  previa: 'before_restore',
  importada: 'imported',
  drive: 'from_drive',
}

/** «20261226T020000Z-diaria»: la fecha y la hora de Greenwich, y de dónde viene. */
const BACKUP_ID = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z-([a-z]+)$/

const twoDigits = (value: number) => String(value).padStart(2, '0')

/**
 * Una copia del destino, leída de su nombre: «2026-12-26 03:00», como las del servidor, en la hora
 * del dispositivo, y de dónde viene. Una con un nombre que esta web no entiende sale tal cual.
 */
export function remoteBackupText(id: string): { title: string; note: string } {
  const at = new Date(BACKUP_ID.test(id) ? id.replace(BACKUP_ID, '$1-$2-$3T$4:$5:$6Z') : '')
  if (Number.isNaN(at.getTime())) return { title: id, note: originText('') }
  const date = `${at.getFullYear()}-${twoDigits(at.getMonth() + 1)}-${twoDigits(at.getDate())}`
  const title = `${date} ${twoDigits(at.getHours())}:${twoDigits(at.getMinutes())}`
  return { title, note: originText(ORIGINS_BY_SUFFIX[id.replace(BACKUP_ID, '$7')] ?? '') }
}

const KIND_NAMES: Partial<Record<string, string>> = { s3: 'S3', sftp: 'SFTP' }

/** Dónde está, para leerlo como el estado: tipo, servidor y *bucket* o carpeta, y cómo va. */
export function destinationFacts(destination: Destination): [string, string][] {
  const { kind, host, path, last_upload_at } = destination
  const facts: [string, string][] = [
    ['Tipo', KIND_NAMES[kind ?? ''] ?? kind ?? ''],
    ['Servidor', host ?? ''],
    kind === 's3' ? ['Bucket', path ?? ''] : ['Carpeta', path || 'La de inicio del usuario'],
    ['Última subida', last_upload_at === null ? 'Todavía ninguna' : dayAndTimeOf(last_upload_at)],
  ]
  const failed = lastFailure(destination)
  if (failed !== null) facts.push(['Último intento', failed])
  return facts
}

/** «Falló el 26 de diciembre, a las 03:04. El destino está lleno.», si fue después de la última buena. */
function lastFailure({ last_upload_at, last_failure_at, last_failure_reason }: Destination) {
  if (last_failure_at === null) return null
  const isLater =
    last_upload_at === null || Date.parse(last_failure_at) > Date.parse(last_upload_at)
  if (!isLater) return null
  const when = `Falló el ${dayAndTimeOf(last_failure_at)}.`
  return last_failure_reason === null ? when : `${when} ${reasonText(last_failure_reason)}`
}
