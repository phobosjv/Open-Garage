import { request } from './api'
import type { DestinationResponse } from './api-types'
import { originText, reasonText, type BackupRequest } from './backups'
import { dayAndTimeOf } from './dates'

export type Destination = DestinationResponse

/** El destino de las copias, fuera del servidor (ADR-0025). Solo contesta a quien la administra. */
export const destinationsApi = {
  upload: () => request<BackupRequest>('POST', '/backup-uploads'),
  disconnect: () => request<void>('DELETE', '/backup-destination'),
  /** `id`, el nombre que la copia tiene allí. */
  fetch: (id: string) =>
    request<BackupRequest>('POST', `/remote-backups/${encodeURIComponent(id)}/fetches`),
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
