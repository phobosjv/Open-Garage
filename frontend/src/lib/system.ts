import { request } from './api'
import type {
  DiskResponse,
  QueueResponse,
  ServiceResponse,
  SystemStatusResponse,
} from './api-types'
import { spaceText } from './backups'
import { dayAndTimeOf } from './dates'

export type SystemStatus = SystemStatusResponse
export type Disk = DiskResponse
export type Service = ServiceResponse
export type Queue = QueueResponse

/** El estado de la instalación y la cola. Solo contesta a quien la administra (SYS-R001). */
export const systemApi = {
  status: (signal?: AbortSignal) => request<SystemStatus>('GET', '/system-status', { signal }),
  queue: (signal?: AbortSignal) => request<Queue>('GET', '/jobs/summary', { signal }),
  /** Devuelve a la cola los que fallaron. Contesta con la cola ya cambiada. */
  retry: () => request<Queue>('POST', '/jobs/retries'),
}

const PLACE_NAMES: Record<string, string> = {
  database: 'la base de datos',
  documents: 'los documentos',
  backups: 'las copias',
}

/** Lo que deja de funcionar con el disco casi lleno, según lo que guarde (system_spec.md). */
const FULL_TEXTS: Record<string, string> = {
  database: 'La aplicación puede dejar de guardar cambios.',
  documents: 'Ya no se pueden subir documentos.',
  backups: 'Puede que la siguiente copia no quepa.',
}

/** «La base de datos, los documentos y las copias». Un sitio que no conoce, tal cual. */
export function holdsText(holds: readonly string[]): string {
  const names = holds.map((place) => PLACE_NAMES[place] ?? place)
  const text = names.length > 1 ? `${names.slice(0, -1).join(', ')} y ${names.at(-1)}` : names[0]
  return capitalized(text ?? '')
}

/** Lo libre y el total, y si queda poco o está casi lleno, qué pasa. */
export function diskText({ holds, state, free_bytes, total_bytes }: Disk): string {
  if (state === 'missing' || free_bytes === null || total_bytes === null) return 'No se encuentra'
  const space = `${spaceText(free_bytes)} libres de ${spaceText(total_bytes)}`
  if (state === 'low') return `Queda poco: ${space}`
  if (state === 'full') return `Casi lleno: ${space}. ${fullText(holds)}`
  return space
}

function fullText(holds: readonly string[]): string {
  return holds
    .map((place) => FULL_TEXTS[place] ?? '')
    .join(' ')
    .trim()
}

const SERVICE_NAMES: Record<string, string> = {
  worker: 'Preparar documentos',
  copias: 'Copias de seguridad',
}

/** Lo que hace cada servicio, para decir que deja de hacerse si se para. */
const SERVICE_WORK: Record<string, string> = {
  worker: 'se están preparando los documentos',
  copias: 'se están haciendo las copias de seguridad',
}

const UNKNOWN_WHY: Record<string, string> = {
  worker: 'no se ha podido leer la base de datos',
  copias: 'falta el disco de las copias',
}

export function serviceName(name: string): string {
  return SERVICE_NAMES[name] ?? name
}

/** «En marcha», «Parado desde el 31 de diciembre, a las 14:02»… Uno nuevo, tal cual. */
export function serviceText({ name, state, last_seen_at }: Service): string {
  if (state === 'running') return 'En marcha'
  if (state === 'stopped' && last_seen_at) return `Parado desde el ${dayAndTimeOf(last_seen_at)}`
  if (state === 'never_seen') return 'No ha arrancado nunca'
  if (state === 'unknown')
    return UNKNOWN_WHY[name] ? `No se sabe: ${UNKNOWN_WHY[name]}` : 'No se sabe'
  return state
}

const FAILURE_TEXTS: Record<string, string> = {
  damaged: 'El fichero está dañado',
  protected: 'El PDF tiene contraseña',
  too_complex: 'Demasiado grande para prepararlo',
  storage_full: 'No quedaba espacio',
  interrupted: 'Se cortó a medias',
  unexpected_error: 'Un error inesperado',
}

/** Por qué falló un documento. Uno nuevo, tal cual: es de una versión más nueva del servidor. */
export function failureText(reason: string): string {
  return FAILURE_TEXTS[reason] ?? reason
}

export const DIFFERENT_VERSIONS =
  'La web y el servidor no son de la misma versión: hay que terminar la actualización.'

/**
 * Lo que va mal, en el orden de la pantalla: discos, servicios y versión (SYS-R007). Los documentos
 * que fallan no están: con un PDF dañado, el aviso no se quitaría nunca.
 */
export function problemsOf(status: SystemStatus, webVersion: string): string[] {
  const disks = status.disks.filter(({ state }) => state !== 'ok').map(diskProblem)
  const services = status.services.filter(({ state }) => state !== 'running').map(serviceProblem)
  const versions = status.version === webVersion ? [] : [DIFFERENT_VERSIONS]
  return [...disks, ...services, ...versions]
}

function diskProblem(disk: Disk): string {
  const where = `el disco de ${holdsText(disk.holds).toLowerCase()}`
  if (disk.state === 'missing') return `No se encuentra ${where}.`
  if (disk.state === 'low' && disk.free_bytes !== null) {
    return `Queda poco espacio en ${where}: ${spaceText(disk.free_bytes)} libres.`
  }
  if (disk.state === 'full') return `${capitalized(where)} está casi lleno. ${fullText(disk.holds)}`
  return `${capitalized(where)}: ${disk.state}.`
}

function serviceProblem(service: Service): string {
  const { name, state, last_seen_at } = service
  const work = SERVICE_WORK[name]
  if (!work) return `${serviceName(name)}: ${lowerFirst(serviceText(service))}.`
  if (state === 'stopped' && last_seen_at) {
    return `No ${work}: el servicio está parado desde el ${dayAndTimeOf(last_seen_at)}.`
  }
  if (state === 'never_seen') return `No ${work}: el servicio no ha arrancado nunca.`
  if (state === 'unknown') return `No se sabe si ${work}: ${UNKNOWN_WHY[name]}.`
  return `${serviceName(name)}: ${lowerFirst(serviceText(service))}.`
}

/** «Y 2 cosas más.», para el aviso del inicio, que solo dice la primera. */
export function moreText(count: number): string {
  if (count === 0) return ''
  return count === 1 ? 'Y 1 cosa más.' : `Y ${count} cosas más.`
}

function capitalized(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1)
}

function lowerFirst(text: string): string {
  return text.charAt(0).toLowerCase() + text.slice(1)
}
