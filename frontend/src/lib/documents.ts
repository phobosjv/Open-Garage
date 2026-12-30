import {
  download,
  request,
  upload,
  type DownloadOptions,
  type Query,
  type UploadOptions,
} from './api'
import type {
  DocumentChangeRequest,
  DocumentKind,
  DocumentResponse,
  ExpiringDocumentResponse,
  ExpiryNotice,
  ExpiryNoticeResponse,
  FileFormat,
  Fit,
  SettingsResponse,
} from './api-types'
import type { Category } from './categories'
import { plainDayOf } from './dates'
import type { Page } from './use-pages'

export interface NewDocument {
  file: File
  title: string
  kind: string
  categoryId: string
  /** Para todos los coches (DOC-R002). */
  isGeneral: boolean
  brands: readonly string[]
  vehicleIds: readonly string[]
  modelIds: readonly string[]
  /** AAAA-MM-DD, o `null` si no se sabe (DOC-R017). */
  issuedOn: string | null
  expiresOn: string | null
}

/** Con el identificador también fuera, que es donde lo espera `usePages`. */
export interface ExpiringDocument extends ExpiringDocumentResponse {
  id: string
}

export const documentsApi = {
  settings: (signal?: AbortSignal) =>
    request<SettingsResponse>('GET', '/document-settings', { signal }),
  /** Los que cumplan todo lo que se pide, del último que se subió al primero. */
  list: (query: Query, signal?: AbortSignal) =>
    request<Page<DocumentResponse>>('GET', '/documents', { query, signal }),
  get: (id: string, signal?: AbortSignal) =>
    request<DocumentResponse>('GET', documentPath(id), { signal }),
  upload: (document: NewDocument, options: UploadOptions) =>
    upload<DocumentResponse>('/documents', toForm(document), options),
  change: (id: string, body: DocumentChangeRequest) =>
    request<DocumentResponse>('PATCH', documentPath(id), { body }),
  /** Con todos los talleres, y dejar de compartirlo. Repetirlo no es un fallo. */
  share: (id: string) => request<void>('PUT', `${documentPath(id)}/sharing`),
  unshare: (id: string) => request<void>('DELETE', `${documentPath(id)}/sharing`),
  /** Para siempre, y solo si está en la papelera. */
  remove: (id: string) => request<void>('DELETE', documentPath(id)),
  /** Vincular a un coche y desvincularlo. Repetirlo no es un fallo. */
  link: (id: string, vehicleId: string) => request<void>('PUT', linkPath(id, vehicleId)),
  unlink: (id: string, vehicleId: string) => request<void>('DELETE', linkPath(id, vehicleId)),
  /** Vuelve a la cola lo que no se pudo leer. Si no queda nada, lo devuelve igual que estaba. */
  retry: (id: string) => request<DocumentResponse>('POST', `${documentPath(id)}/retries`),
  /** Lo que se ve de él, entero o por partes. */
  read: (document: Openable, options: DownloadOptions) =>
    download(`${documentPath(document.id)}/${shownFile(document) ?? 'file'}`, options),
  /** Lo del taller que ha caducado o caduca pronto, del que caduca antes al que caduca después. */
  expiring: async (query: Query, signal?: AbortSignal): Promise<Page<ExpiringDocument>> => {
    const path = '/expiring-documents'
    const { items, total } = await request<Page<ExpiringDocumentResponse>>('GET', path, {
      query,
      signal,
    })
    return { items: items.map((one) => ({ ...one, id: one.document.id })), total }
  },
  /** Si avisa de que caduca. No, si otro lo tapa (DOC-R019). */
  expiryNotice: (id: string, signal?: AbortSignal) =>
    request<ExpiryNoticeResponse>('GET', `${documentPath(id)}/expiry-notice`, { signal }),
}

/** El identificador puede venir de la dirección de la página: no se usa sin codificar. */
export function documentPath(id: string): string {
  return `/documents/${encodeURIComponent(id)}`
}

function linkPath(id: string, vehicleId: string): string {
  return `${documentPath(id)}/vehicles/${encodeURIComponent(vehicleId)}`
}

function toForm(document: NewDocument): FormData {
  const { file, title, kind, categoryId, isGeneral, brands, vehicleIds, modelIds } = document
  const { issuedOn, expiresOn } = document
  const form = new FormData()
  form.append('title', title)
  form.append('kind', kind)
  form.append('category_id', categoryId)
  form.append('is_general', String(isGeneral))
  for (const name of brands) form.append('brands', name)
  for (const id of vehicleIds) form.append('vehicle_ids', id)
  for (const id of modelIds) form.append('model_ids', id)
  // Vacía, el servidor la rechazaría: sin ella, el documento no la tiene.
  if (issuedOn !== null) form.append('issued_on', issuedOn)
  if (expiresOn !== null) form.append('expires_on', expiresOn)
  form.append('file', file, file.name)
  return form
}

type Openable = Pick<DocumentResponse, 'id' | 'file' | 'preparation'>

/** Un Word o un Excel se ve en su versión en PDF. Mientras no la tenga, `null`. */
function shownFile({ file, preparation }: Openable): 'file' | 'pdf' | null {
  if (file.format !== 'docx' && file.format !== 'xlsx') return 'file'
  return preparation.has_pdf ? 'pdf' : null
}

/** Dónde lo abre el navegador, por esa página si se dice. `null` si todavía no se puede ver. */
export function openUrl(document: Openable, page: number | null = null): string | null {
  const file = shownFile(document)
  if (file === null) return null
  const url = `/api/v1${documentPath(document.id)}/${file}`
  return page === null ? url : `${url}#page=${page}`
}

/** Lo que necesita saber el visor y no va en su dirección (WEB-R002). */
export interface ViewerLocationState {
  page?: number
  /** La búsqueda desde la que se llega, para marcar lo que encontró. */
  searchId?: string
}

/** El visor. `null` si no se ve en él: todavía no se puede, o es un TXT, que lo muestra el navegador. */
export function viewerPath(document: Openable): string | null {
  if (document.file.format === 'txt' || shownFile(document) === null) return null
  return `/documentos/${encodeURIComponent(document.id)}/ver`
}

/** Una foto y un TXT son una sola cosa: nada habla de páginas. */
export function hasPages(document: Pick<DocumentResponse, 'file'>): boolean {
  return !isPhoto(document) && document.file.format !== 'txt'
}

export function isPhoto({ file }: Pick<DocumentResponse, 'file'>): boolean {
  return file.format === 'jpg' || file.format === 'png' || file.format === 'webp'
}

/** El fichero original, para guardarlo. */
export function downloadUrl(id: string): string {
  return `/api/v1${documentPath(id)}/file?download=true`
}

export const FORMAT_NAMES: Record<FileFormat, string> = {
  pdf: 'PDF',
  jpg: 'JPG',
  png: 'PNG',
  webp: 'WebP',
  txt: 'Texto',
  docx: 'Word',
  xlsx: 'Excel',
}

export const BYTES_PER_MB = 1024 * 1024

/** «17,5 MB», o «340 KB» si no llega a un mega. */
export function sizeText(bytes: number): string {
  const [amount, unit] =
    bytes < BYTES_PER_MB ? [Math.ceil(bytes / 1024), 'KB'] : [bytes / BYTES_PER_MB, 'MB']
  return `${amount.toLocaleString('es-ES', { maximumFractionDigits: 1 })} ${unit}`
}

export const DOCUMENT_KIND_NAMES: Record<DocumentKind, string> = {
  manual: 'Manual',
  diagram: 'Esquema',
  parts: 'Despiece',
  guide: 'Guía',
  datasheet: 'Ficha técnica',
  bulletin: 'Boletín',
  invoice: 'Factura',
  photo: 'Foto',
  other: 'Otro',
}

/** Por qué sirve un documento para el coche elegido (SEA-R008). */
export const FIT_NAMES: Record<Fit, string> = {
  vehicle: 'De este coche',
  model: 'De su modelo',
  other_engine: 'Mismo modelo, otro motor',
  general: 'General',
}

/** «Caducó el 3 de marzo de 2027», o «Caduca el…» si aún no ha llegado (DOC-R018). */
export function expiryText(notice: ExpiryNotice, expiresOn: string): string {
  return `${notice === 'expired' ? 'Caducó' : 'Caduca'} el ${plainDayOf(expiresOn)}`
}

/** «Manual, en Motor». Si no se sabe cómo se llama la categoría, solo el tipo. */
export function describeDocument(
  { kind, category_id }: Pick<DocumentResponse, 'kind' | 'category_id'>,
  categories: readonly Category[],
): string {
  const category = categories.find(({ id }) => id === category_id)
  const name = DOCUMENT_KIND_NAMES[kind]
  return category ? `${name}, en ${category.name}` : name
}
