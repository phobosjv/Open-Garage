import { request, upload, type UploadOptions } from './api'
import type {
  DocumentChangeRequest,
  DocumentKind,
  DocumentResponse,
  FileFormat,
  Fit,
  SettingsResponse,
} from './api-types'
import type { Category } from './categories'

export interface NewDocument {
  file: File
  title: string
  kind: string
  categoryId: string
  vehicleIds: readonly string[]
  modelIds: readonly string[]
}

export const documentsApi = {
  settings: (signal?: AbortSignal) =>
    request<SettingsResponse>('GET', '/document-settings', { signal }),
  get: (id: string, signal?: AbortSignal) =>
    request<DocumentResponse>('GET', documentPath(id), { signal }),
  upload: (document: NewDocument, options: UploadOptions) =>
    upload<DocumentResponse>('/documents', toForm(document), options),
  change: (id: string, body: DocumentChangeRequest) =>
    request<DocumentResponse>('PATCH', documentPath(id), { body }),
  /** Vincular a un coche y desvincularlo. Repetirlo no es un fallo. */
  link: (id: string, vehicleId: string) => request<void>('PUT', linkPath(id, vehicleId)),
  unlink: (id: string, vehicleId: string) => request<void>('DELETE', linkPath(id, vehicleId)),
  /** Vuelve a la cola lo que no se pudo leer. Si no queda nada, lo devuelve igual que estaba. */
  retry: (id: string) => request<DocumentResponse>('POST', `${documentPath(id)}/retries`),
}

/** El identificador puede venir de la dirección de la página: no se usa sin codificar. */
function documentPath(id: string): string {
  return `/documents/${encodeURIComponent(id)}`
}

function linkPath(id: string, vehicleId: string): string {
  return `${documentPath(id)}/vehicles/${encodeURIComponent(vehicleId)}`
}

function toForm({ file, title, kind, categoryId, vehicleIds, modelIds }: NewDocument): FormData {
  const form = new FormData()
  form.append('title', title)
  form.append('kind', kind)
  form.append('category_id', categoryId)
  for (const id of vehicleIds) form.append('vehicle_ids', id)
  for (const id of modelIds) form.append('model_ids', id)
  form.append('file', file, file.name)
  return form
}

type Openable = Pick<DocumentResponse, 'id' | 'file' | 'preparation'>

/**
 * Dónde lo abre el navegador, por esa página si se dice. Un Word o un Excel, en su versión en PDF:
 * mientras no la tenga, `null`.
 */
export function openUrl(document: Openable, page: number | null = null): string | null {
  const { id, file, preparation } = document
  const isOffice = file.format === 'docx' || file.format === 'xlsx'
  if (isOffice && !preparation.has_pdf) return null
  const url = `/api/v1${documentPath(id)}/${isOffice ? 'pdf' : 'file'}`
  return page === null ? url : `${url}#page=${page}`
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

/** «Manual, en Motor». Si no se sabe cómo se llama la categoría, solo el tipo. */
export function describeDocument(
  { kind, category_id }: Pick<DocumentResponse, 'kind' | 'category_id'>,
  categories: readonly Category[],
): string {
  const category = categories.find(({ id }) => id === category_id)
  const name = DOCUMENT_KIND_NAMES[kind]
  return category ? `${name}, en ${category.name}` : name
}
