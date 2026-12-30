import type {
  DocumentChangeRequest,
  DocumentKind,
  DocumentResponse,
  Role,
} from '../../lib/api-types'
import { fieldError } from '../../lib/api'
import { documentsApi, type NewDocument } from '../../lib/documents'
import { textOf, textOrNull } from '../../lib/form-values'
import type { Vehicle, VehicleModel } from '../../lib/vehicles'
import { suggestionFor } from './chosen-file'

/** Para qué coches sirve un documento: todos, unas marcas, unos modelos o unos coches (DOC-R002). */
export interface Links {
  isGeneral: boolean
  /** Como salen en la lista de marcas. */
  brands: readonly string[]
  vehicles: readonly Vehicle[]
  models: readonly VehicleModel[]
}

export const NO_LINKS: Links = { isGeneral: false, brands: [], vehicles: [], models: [] }

/** Lo escrito en el formulario, tal cual. */
export interface DocumentDraft extends Links {
  title: string
  kind: string
  category_id: string
  /** AAAA-MM-DD, como la da el calendario. Vacía si no se sabe (DOC-R017). */
  issued_on: string
  expires_on: string
}

export interface UploadDraft extends DocumentDraft {
  file: File | null
}

export interface EditDraft extends DocumentDraft {
  description: string
}

export function emptyUpload(vehicle: Vehicle | null, category_id = ''): UploadDraft {
  const vehicles = vehicle ? [vehicle] : []
  const dates = { issued_on: '', expires_on: '' }
  return { file: null, title: '', kind: '', category_id, ...dates, ...NO_LINKS, vehicles }
}

/** Con el fichero elegido y lo que se propone para él. Lo que ha escrito la persona no se toca. */
export function withFile(draft: UploadDraft, file: File): UploadDraft {
  const before = suggestionFor(draft.file)
  const next = suggestionFor(file)
  return {
    ...draft,
    file,
    title: draft.title === before.title ? next.title : draft.title,
    kind: draft.kind === before.kind ? next.kind : draft.kind,
  }
}

export function newDocumentOf(draft: UploadDraft, file: File): NewDocument {
  return {
    file,
    title: draft.title,
    kind: draft.kind,
    categoryId: draft.category_id,
    isGeneral: draft.isGeneral,
    brands: draft.brands,
    vehicleIds: idsOf(draft.vehicles),
    modelIds: idsOf(draft.models),
    issuedOn: textOrNull(draft.issued_on),
    expiresOn: textOrNull(draft.expires_on),
  }
}

export function draftOf(document: DocumentResponse, links: Links): EditDraft {
  const { title, kind, category_id, description, issued_on, expires_on } = document
  return {
    title,
    kind,
    category_id,
    description: textOf(description),
    issued_on: textOf(issued_on),
    expires_on: textOf(expires_on),
    ...links,
  }
}

/** Los que se pueden dejar vacíos: vacío es que no se sabe. */
const OPTIONAL = ['description', 'issued_on', 'expires_on'] as const

/** Solo lo que ha cambiado: lo demás lo puede haber corregido otra persona mientras tanto. */
export function changesOf(before: EditDraft, now: EditDraft): DocumentChangeRequest {
  const changes: DocumentChangeRequest = {}
  if (now.title !== before.title) changes.title = now.title
  if (now.kind !== before.kind) changes.kind = now.kind as DocumentKind
  if (now.category_id !== before.category_id) changes.category_id = now.category_id
  for (const name of OPTIONAL) {
    if (now[name] !== before[name]) changes[name] = textOrNull(now[name])
  }
  if (now.isGeneral !== before.isGeneral) changes.is_general = now.isGeneral
  if (!hasSameItems(now.brands, before.brands)) changes.brands = [...now.brands]
  if (!hasSameItems(now.models, before.models)) changes.model_ids = idsOf(now.models)
  return changes
}

/** Al subirlo hay que elegirlo, y al cambiarlo no se puede dejar sin nada (DOC-R002). */
export function ensureSaysWhatFor({ isGeneral, brands, models, vehicles }: Links): void {
  if (isGeneral || brands.length + models.length + vehicles.length > 0) return
  throw fieldError(
    'is_general',
    'Elige para qué coches sirve: todos, unas marcas, unos modelos o unos coches',
  )
}

/** «Caduca el» no va antes que la fecha del documento (DOC-R017). */
export function ensureDatesInOrder({ issued_on, expires_on }: DocumentDraft): void {
  // Como AAAA-MM-DD, el orden de las letras es el de los días.
  if (issued_on === '' || expires_on === '' || expires_on >= issued_on) return
  throw fieldError('expires_on', 'Caduca antes de la fecha del documento. Revisa las dos')
}

export function hasSameLinks(one: Links, other: Links): boolean {
  return (
    one.isGeneral === other.isGeneral &&
    hasSameItems(one.brands, other.brands) &&
    hasSameItems(one.models, other.models) &&
    hasSameItems(one.vehicles, other.vehicles)
  )
}

/** Los coches van de uno en uno, y aparte: también se vinculan a lo que comparte otro taller. */
export async function saveVehicles(id: string, before: Links, now: Links): Promise<void> {
  for (const vehicle of without(now.vehicles, before.vehicles)) {
    await documentsApi.link(id, vehicle.id)
  }
  for (const vehicle of without(before.vehicles, now.vehicles)) {
    await documentsApi.unlink(id, vehicle.id)
  }
}

export function isSameDraft<Draft extends DocumentDraft>(one: Draft, other: Draft): boolean {
  const names = Object.keys(one) as (keyof Draft)[]
  return names.every((name) => {
    const [mine, theirs] = [one[name], other[name]]
    return Array.isArray(mine) && Array.isArray(theirs)
      ? hasSameItems(mine, theirs)
      : mine === theirs
  })
}

/** Quién corrige sus datos (DOC-R011). Cualquiera puede vincularlo a sus coches. */
export function canCorrect(document: DocumentResponse, role: Role | null): boolean {
  return document.is_own || role === 'admin'
}

/** Quién lo comparte y quién lo elimina para siempre: el responsable de su taller (DOC-R010, DOC-R012). */
export function canManage(document: DocumentResponse, role: Role | null): boolean {
  return document.is_own && role !== null && role !== 'user'
}

/** Un coche o un modelo. Una marca es su nombre. */
export type Item = Readonly<{ id: string }>

/** Los de `items` que no están en `others`. */
export function without<T extends Item>(items: readonly T[], others: readonly Item[]): T[] {
  return items.filter(({ id }) => !others.some((other) => other.id === id))
}

function hasSameItems(one: readonly (Item | string)[], other: readonly (Item | string)[]) {
  const theirs = new Set(other.map(keyOf))
  return one.length === other.length && one.every((item) => theirs.has(keyOf(item)))
}

function keyOf(item: Item | string): string {
  return typeof item === 'string' ? item : item.id
}

function idsOf(items: readonly Item[]): string[] {
  return items.map(({ id }) => id)
}
