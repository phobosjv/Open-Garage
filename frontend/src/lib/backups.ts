import { request, upload, type UploadOptions } from './api'
import type {
  BackupResponse,
  DestinationResponse,
  ExportResponse,
  LastBackupResponse,
  RequestResponse,
  RestorationRequest,
  StatusResponse,
} from './api-types'
import { dayAndTimeOf } from './dates'
import { sizeText } from './documents'
import type { Page } from './use-pages'

export type Backup = BackupResponse
export type BackupStatus = StatusResponse
export type BackupRequest = RequestResponse
export type CurrentExport = ExportResponse

interface PageQuery {
  limit: number
  offset: number
}

/** Las copias de seguridad de la instalación. Solo contesta a quien la administra. */
export const backupsApi = {
  status: (signal?: AbortSignal) => request<BackupStatus>('GET', '/backup-status', { signal }),
  list: (query: PageQuery, signal?: AbortSignal) =>
    request<Page<Backup>>('GET', '/backups', { query: { ...query }, signal }),
  take: () => request<BackupRequest>('POST', '/backups'),
  restore: (id: string, body: RestorationRequest) =>
    request<BackupRequest>('POST', `/backups/${encodeURIComponent(id)}/restorations`, { body }),
  export: (id: string) =>
    request<BackupRequest>('POST', `/backups/${encodeURIComponent(id)}/exports`),
  /** Si no hay ninguna, o ya ha caducado, falla con «no encontrado». */
  currentExport: (signal?: AbortSignal) =>
    request<CurrentExport>('GET', '/backup-exports/current', { signal }),
  import: (file: File, options: UploadOptions) => {
    const form = new FormData()
    form.append('file', file)
    return upload<BackupRequest>('/backup-imports', form, options)
  },
}

/**
 * Se descarga con un enlace: el navegador la guarda directamente en el disco. Leída por la web, una de
 * muchos GB no cabría en su memoria.
 */
export const EXPORT_FILE_URL = '/api/v1/backup-exports/current/file'

// La API puede traer valores nuevos que esta web aún no conoce: cada texto tiene uno para entonces.

const ORIGIN_NAMES: Partial<Record<string, string>> = {
  daily: 'Diaria',
  manual: 'Hecha a mano',
  before_restore: 'Previa a restaurar',
  imported: 'Importada',
  from_drive: 'Traída del destino',
}

/** De dónde viene una copia. */
export function originText(origin: string): string {
  return ORIGIN_NAMES[origin] ?? 'De otro tipo'
}

const KIND_TEXTS: Partial<Record<string, string>> = {
  backup: 'hacer una copia',
  upload: 'subir al destino',
  export: 'exportar una copia',
  fetch: 'traer una copia del destino',
  restore: 'restaurar una copia',
  connect: 'probar el destino',
  import: 'importar una copia',
}

/** Qué hace un encargo, para seguir a «al»: «al hacer una copia». */
export function kindText(kind: string): string {
  return KIND_TEXTS[kind] ?? 'hacer un encargo'
}

/** «Hacer una copia: en marcha». */
export function requestText({ kind, status }: BackupRequest): string {
  const what = kindText(kind)
  const how = status === 'running' ? 'en marcha' : 'esperando su turno'
  return `${what.charAt(0).toUpperCase()}${what.slice(1)}: ${how}`
}

const REASON_TEXTS: Partial<Record<string, string>> = {
  unexpected_error: 'Ha fallado algo inesperado. El registro del servidor tiene el detalle.',
  interrupted: 'Se cortó a medias: el servidor se apagó o se reinició.',
  storage_full: 'No había sitio en el disco de las copias.',
  target_unavailable:
    'No se pudo escribir en la carpeta de las copias. Mira si su disco está conectado.',
  no_key: 'Falta la clave de cifrado en el servidor.',
  not_connected: 'No hay ningún destino conectado.',
  remote_unauthorized: 'El destino no acepta los datos de acceso: hay que conectarlo otra vez.',
  remote_not_found: 'En el destino no está el bucket o la carpeta, o no deja escribir en ellos.',
  remote_host_changed:
    'El servidor SFTP no es el de antes: su huella ha cambiado. No se le ha enviado nada, tampoco la contraseña.',
  remote_full: 'El destino está lleno.',
  remote_unreachable: 'No se pudo llegar al destino: no hay internet, o no responde.',
  wrong_key: 'No se abre con la clave de cifrado de este servidor.',
  not_an_export: 'El fichero no es una copia exportada de Open Garage.',
  damaged: 'La copia está dañada: no pasa la comprobación.',
  newer_version: 'La copia es de una versión más nueva de la aplicación. Actualízala antes.',
  migration_failed: 'La copia no se pudo poner al día, y se volvió a los datos de antes.',
}

/** Por qué falló un encargo. El motivo es un código de una lista cerrada, nunca un mensaje. */
export function reasonText(reason: string): string {
  return REASON_TEXTS[reason] ?? `Ha fallado por un motivo que esta web no conoce: ${reason}.`
}

const BYTES_PER_GB = 1024 * 1024 * 1024

/** «51,2 GB», o como el tamaño de un documento si no llega a un giga. */
export function spaceText(bytes: number): string {
  if (bytes < BYTES_PER_GB) return sizeText(bytes)
  const amount = (bytes / BYTES_PER_GB).toLocaleString('es-ES', { maximumFractionDigits: 1 })
  return `${amount} GB`
}

/** Lo más que deja subir el servidor web (`frontend/nginx.conf`). */
export const MAX_IMPORT_BYTES = 64 * BYTES_PER_GB
/** Lo que deja siempre libre en el disco de las copias (OPS-R004). */
const MARGIN_BYTES = 2 * BYTES_PER_GB
/** Como empieza todo lo que cifra rclone: «RCLONE» y dos ceros. */
const ENCRYPTED_START = [0x52, 0x43, 0x4c, 0x4f, 0x4e, 0x45, 0x00, 0x00]

/**
 * Por qué no se puede importar ese fichero ahora, o `null`. Se mira antes de enviarlo: si el servidor
 * lo rechaza a medias, el navegador solo ve un fallo de la red.
 */
export async function importProblem(file: File, status: BackupStatus): Promise<string | null> {
  if (!status.has_key) return 'Falta la clave de cifrado en el servidor. Sin ella no se abre.'
  if (status.requests.some(({ kind }) => kind === 'import')) {
    return 'Ya hay una copia esperando a importarse. Espera a que termine.'
  }
  if (file.size > MAX_IMPORT_BYTES) return 'Pasa de 64 GB, lo más que se puede subir.'
  if (status.free_bytes - file.size < MARGIN_BYTES) {
    const free = spaceText(status.free_bytes)
    return `No cabe: en el disco de las copias quedan ${free}, y siempre se dejan 2 GB libres.`
  }
  const start = new Uint8Array(await file.slice(0, ENCRYPTED_START.length).arrayBuffer())
  const isEncrypted =
    start.length === ENCRYPTED_START.length &&
    ENCRYPTED_START.every((byte, at) => start[at] === byte)
  return isEncrypted
    ? null
    : 'No es una copia exportada de Open Garage. Su nombre acaba en .tar.bin.'
}

/** «2026-12-26 03:00, 110 MB». Sin tamaño si su lista no se pudo leer. */
export function backupText({ label, bytes }: LastBackupResponse): string {
  return bytes === null ? label : `${label}, ${spaceText(bytes)}`
}

/** Si hay un destino conectado y cuándo se subió a él por última vez. */
export function destinationText({ connected, last_upload_at }: DestinationResponse): string {
  if (!connected) return 'Sin conectar'
  if (last_upload_at === null) return 'Conectado, sin nada subido todavía'
  return `Conectado. Última subida: ${dayAndTimeOf(last_upload_at)}`
}
